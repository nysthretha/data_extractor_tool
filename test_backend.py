"""Test backend data processing logic against test_data.xls."""
import sys
import os
sys.path.insert(0, os.path.dirname(__file__))

from app import (
    read_xls_file, parse_dates, parse_age, parse_diagnoses,
    apply_filters, deidentify, add_diagnosis_columns, add_derived_fields,
    process_for_export
)
import pandas as pd

TEST_FILE = os.path.join(os.path.dirname(__file__), 'test_data.xls')

def test_read():
    df = read_xls_file(TEST_FILE)
    assert len(df) == 7, f"Expected 7 rows (including dupe), got {len(df)}"
    assert len(df.columns) == 27, f"Expected 27 columns, got {len(df.columns)}"
    print(f"  [OK] Read {len(df)} rows, {len(df.columns)} columns")
    return df

def test_parse_dates(df):
    df = parse_dates(df.copy())
    assert pd.notna(df['Muracat_Tarihi'].iloc[0]), "Date parsing failed"
    # Verify dayfirst: 15.01.2026 should be Jan 15, not day=1 month=15
    assert df['Muracat_Tarihi'].iloc[0].month == 1
    assert df['Muracat_Tarihi'].iloc[0].day == 15
    print("  [OK] Date parsing correct (dayfirst=True)")
    return df

def test_parse_age(df):
    df = parse_age(df.copy())
    assert df['Yas'].iloc[0] == 63
    assert df['Yas'].iloc[2] == 8
    print("  [OK] Age parsing correct")
    return df

def test_dedup(df):
    before = len(df)
    deduped = df.drop_duplicates(subset=['Islem_No'], keep='first').reset_index(drop=True)
    assert len(deduped) == 6, f"Expected 6 after dedup, got {len(deduped)}"
    print(f"  [OK] Dedup: {before} -> {len(deduped)} (removed {before - len(deduped)})")
    return deduped

def test_diagnoses():
    # Single diagnosis
    r = parse_diagnoses("J06.9-Akut üst solunum yolu enfeksiyonu, tanımlanmamış")
    assert len(r) == 1
    assert r[0] == ('J06.9', 'Akut üst solunum yolu enfeksiyonu, tanımlanmamış')

    # Multiple diagnoses with comma in description
    r = parse_diagnoses("R51-Baş ağrısı,J06.9-Akut üst solunum yolu enfeksiyonu, tanımlanmamış")
    assert len(r) == 2
    assert r[0] == ('R51', 'Baş ağrısı')
    assert r[1] == ('J06.9', 'Akut üst solunum yolu enfeksiyonu, tanımlanmamış')

    # Three diagnoses
    r = parse_diagnoses("N20.0-Böbrek taşı,N23-Renal kolik, tanımlanmamış,R10.1-Üst karın ağrısı")
    assert len(r) == 3
    assert r[0][0] == 'N20.0'
    assert r[1][0] == 'N23'
    assert r[2][0] == 'R10.1'

    # Tricky comma + space before next ICD
    r = parse_diagnoses("M79.99-Yumuşak doku bozukluğu, tanımlanmamış, yer tanımlanmamış ,R42-Baş dönmesi (Vertigo)")
    assert len(r) == 2
    assert r[0][0] == 'M79.99'
    assert r[1][0] == 'R42'

    # Empty
    assert parse_diagnoses('') == []
    assert parse_diagnoses(None) == []

    print("  [OK] Diagnosis parsing handles all cases")

def test_filters(df):
    # Sex filter
    f = apply_filters(df, {'sex': ['Erkek']})
    assert all(f['Cinsiyet'] == 'Erkek')
    print(f"  [OK] Sex filter: {len(f)} Erkek rows")

    # Age filter
    f = apply_filters(df, {'age_min': 40, 'age_max': 80})
    assert all((f['Yas'] >= 40) & (f['Yas'] <= 80))
    print(f"  [OK] Age filter 40-80: {len(f)} rows")

    # ICD filter (prefix)
    f = apply_filters(df, {'icd_codes': ['N20']})
    assert len(f) == 1  # Only the renal kolik patient
    print(f"  [OK] ICD filter N20: {len(f)} row")

    # Triage empty filter
    f = apply_filters(df, {'triage': ['Boş']})
    assert len(f) == 2  # Ali Kaya (child) + Hülya Şen (günübirlik)
    print(f"  [OK] Triage=Boş: {len(f)} rows")

    # Date filter
    f = apply_filters(df, {'date_start': '2026-01-16', 'date_end': '2026-01-17'})
    assert all(f['Muracat_Tarihi'].dt.day >= 16)
    print(f"  [OK] Date filter Jan 16-17: {len(f)} rows")

def test_deidentify(df):
    result = deidentify(df)
    # PII columns removed
    for col in ['TC_Kimlik_No', 'Telefon_No', 'Adi_Soyadi', 'Adres']:
        assert col not in result.columns, f"{col} should be removed"
    # Doctor anonymized
    assert result['Doktor_Adi'].iloc[0].startswith('Dr_')
    # Study IDs
    assert result['Islem_No'].iloc[0] == 'STUDY_0001'
    # Birth date coarsened to year
    import numpy as np
    assert np.issubdtype(type(result['Dogum_Tarihi'].iloc[0]), np.integer)
    print("  [OK] De-identification correct")

def test_full_pipeline(df):
    result = process_for_export(df)
    # Check diagnosis columns exist
    for col in ['ICD_Birincil', 'Tani_Birincil', 'ICD_Tum', 'Tani_Tum', 'Tani_Sayisi']:
        assert col in result.columns, f"Missing {col}"
    # Check derived fields
    for col in ['Basvuru_Saat', 'Basvuru_Gun', 'Basvuru_Ay', 'Basvuru_Yil',
                'Muayene_Bekleme_dk', 'Muayene_Sure_dk', 'Yas_Grubu']:
        assert col in result.columns, f"Missing derived field {col}"
    # Check values
    assert result['Tani_Sayisi'].iloc[0] == 2  # First row has 2 diagnoses
    assert result['Yas_Grubu'].iloc[0] == '40-64', f"Got {result['Yas_Grubu'].iloc[0]}"
    assert result['Basvuru_Saat'].iloc[0] == 8  # 08:30
    print(f"  [OK] Full pipeline: {len(result)} rows, {len(result.columns)} columns")
    print(f"  Columns: {result.columns.tolist()}")

def test_csv_export(df):
    result = process_for_export(df)
    outpath = '/tmp/test_export.csv'
    result.to_csv(outpath, index=False, encoding='utf-8-sig')
    # Re-read and verify
    back = pd.read_csv(outpath, encoding='utf-8-sig')
    assert len(back) == len(result)
    assert 'TC_Kimlik_No' not in back.columns
    print(f"  [OK] CSV export/re-read: {len(back)} rows")
    os.remove(outpath)

if __name__ == '__main__':
    print("=== Backend Tests ===\n")

    print("1. Reading .xls file")
    df = test_read()

    print("\n2. Parsing dates")
    df = test_parse_dates(df)

    print("\n3. Parsing ages")
    df = test_parse_age(df)

    print("\n4. Deduplication")
    df = test_dedup(df)

    print("\n5. Diagnosis parsing")
    test_diagnoses()

    print("\n6. Filters")
    test_filters(df)

    print("\n7. De-identification")
    test_deidentify(df)

    print("\n8. Full export pipeline")
    test_full_pipeline(df)

    print("\n9. CSV export round-trip")
    test_csv_export(df)

    print("\n=== All tests passed! ===")
