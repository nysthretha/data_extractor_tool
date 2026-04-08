"""Fonet Research Data Extractor - Flask Backend."""
import os
import re
import json
import uuid
from datetime import datetime

import pandas as pd
import xlrd
from flask import (
    Flask, render_template, request, jsonify, send_file, session
)

app = Flask(__name__)
app.secret_key = os.urandom(24)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
UPLOAD_DIR = os.path.join(BASE_DIR, 'uploads')
EXPORT_DIR = os.path.join(BASE_DIR, 'exports')
PROFILE_DIR = os.path.join(BASE_DIR, 'profiles')

for d in (UPLOAD_DIR, EXPORT_DIR, PROFILE_DIR):
    os.makedirs(d, exist_ok=True)

# Column name mapping (Turkish header -> internal key)
COLUMNS = [
    'Organizasyon', 'TC_Kimlik_No', 'Islem_No', 'Telefon_No', 'Adi_Soyadi',
    'Cinsiyet', 'Yas', 'Dogum_Tarihi', 'Muracat_Tarihi', 'Muayene_Tarihi',
    'Muayene_Bitis_Tarihi', 'Muayene_Durumu', 'Birim_Adi', 'Doktor_Adi',
    'Doktor_Uzmanlik', 'Hasta_Turu', 'Hasta_Tanilari', 'Mhrs', 'Sevk_Tipi',
    'Muayene_Tipi', 'Kabul_Sekli', 'Vaka_Turu', 'Triaj', 'Taburcu_Tipi',
    'Adres', 'Il', 'Ilce'
]

# PII columns to strip entirely
PII_STRIP = ['TC_Kimlik_No', 'Telefon_No', 'Adi_Soyadi', 'Adres']

# Turkish day names
TURKISH_DAYS = {
    0: 'Pazartesi', 1: 'Salı', 2: 'Çarşamba',
    3: 'Perşembe', 4: 'Cuma', 5: 'Cumartesi', 6: 'Pazar'
}

# In-memory data store (single-user app)
data_store = {
    'raw_df': None,       # Raw concatenated dataframe (with PII, for filtering)
    'file_count': 0,
    'upload_id': None,
}


def read_xls_file(filepath):
    """Read a Fonet .xls export file and return a DataFrame."""
    wb = xlrd.open_workbook(filepath)
    sheet = wb.sheet_by_index(0)

    rows = []
    for row_idx in range(1, sheet.nrows):  # skip header row
        row = []
        for col_idx in range(min(sheet.ncols, 27)):
            cell = sheet.cell(row_idx, col_idx)
            if cell.ctype == xlrd.XL_CELL_EMPTY:
                row.append('')
            else:
                row.append(str(cell.value).strip())
        # Pad with empty strings if fewer than 27 columns
        while len(row) < 27:
            row.append('')
        rows.append(row)

    df = pd.DataFrame(rows, columns=COLUMNS)
    return df


def parse_dates(df):
    """Parse Turkish date format DD.MM.YYYY HH:MM:SS into datetime."""
    date_cols = ['Muracat_Tarihi', 'Muayene_Tarihi', 'Muayene_Bitis_Tarihi', 'Dogum_Tarihi']
    for col in date_cols:
        df[col] = pd.to_datetime(df[col], format='%d.%m.%Y %H:%M:%S', errors='coerce', dayfirst=True)
    return df


def parse_age(df):
    """Convert age column to numeric."""
    # Age might be float string like "63.0" from xlrd
    df['Yas'] = pd.to_numeric(df['Yas'], errors='coerce')
    df['Yas'] = df['Yas'].fillna(0).astype(int)
    return df


def parse_diagnoses(diag_str):
    """Parse the Hasta Tanıları field into list of (icd_code, description) tuples.

    Uses regex split on comma followed by ICD code pattern to handle
    commas within diagnosis descriptions.
    """
    if not diag_str or pd.isna(diag_str) or str(diag_str).strip() == '':
        return []

    diag_str = str(diag_str).strip()
    # Split on comma followed by a letter and digit (start of ICD code)
    parts = re.split(r',(?=[A-Z]\d)', diag_str)

    results = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        # Split on first hyphen to separate ICD code from description
        match = re.match(r'^([A-Z]\d[\d.]*)-(.+)$', part)
        if match:
            results.append((match.group(1), match.group(2).strip()))
        else:
            # Fallback: treat whole thing as description with no code
            results.append(('', part))
    return results


def apply_filters(df, filters):
    """Apply filter criteria to the dataframe. Returns filtered copy."""
    mask = pd.Series(True, index=df.index)

    # Date range filter
    if filters.get('date_start'):
        start = pd.to_datetime(filters['date_start'], format='%Y-%m-%d', errors='coerce')
        if pd.notna(start):
            mask &= df['Muracat_Tarihi'] >= start

    if filters.get('date_end'):
        end = pd.to_datetime(filters['date_end'], format='%Y-%m-%d', errors='coerce')
        if pd.notna(end):
            # Include the full end day
            mask &= df['Muracat_Tarihi'] <= end + pd.Timedelta(days=1) - pd.Timedelta(seconds=1)

    # Department filter
    if filters.get('departments'):
        depts = filters['departments']
        if depts:
            mask &= df['Birim_Adi'].isin(depts)

    # ICD code filter (prefix matching, any diagnosis)
    if filters.get('icd_codes'):
        codes = [c.strip().upper() for c in filters['icd_codes'] if c.strip()]
        if codes:
            def has_matching_icd(diag_str):
                parsed = parse_diagnoses(diag_str)
                for icd, _ in parsed:
                    for code in codes:
                        if icd.upper().startswith(code):
                            return True
                return False
            mask &= df['Hasta_Tanilari'].apply(has_matching_icd)

    # Age filter
    if filters.get('age_min') is not None and filters['age_min'] != '':
        mask &= df['Yas'] >= int(filters['age_min'])
    if filters.get('age_max') is not None and filters['age_max'] != '':
        mask &= df['Yas'] <= int(filters['age_max'])

    # Sex filter
    if filters.get('sex'):
        sexes = filters['sex']
        if sexes:
            mask &= df['Cinsiyet'].isin(sexes)

    # Triage filter
    if filters.get('triage'):
        triage_vals = filters['triage']
        if triage_vals:
            triage_mask = pd.Series(False, index=df.index)
            non_empty = [t for t in triage_vals if t != 'Boş']
            if non_empty:
                triage_mask |= df['Triaj'].isin(non_empty)
            if 'Boş' in triage_vals:
                triage_mask |= (df['Triaj'] == '') | df['Triaj'].isna()
            mask &= triage_mask

    # Patient type filter
    if filters.get('patient_type'):
        ptypes = filters['patient_type']
        if ptypes:
            mask &= df['Hasta_Turu'].isin(ptypes)

    # Case type filter
    if filters.get('case_type'):
        ctypes = filters['case_type']
        if ctypes:
            mask &= df['Vaka_Turu'].isin(ctypes)

    return df[mask].copy()


def deidentify(df):
    """De-identify the dataframe. Returns a new dataframe."""
    df = df.copy()

    # Drop PII columns
    df = df.drop(columns=[c for c in PII_STRIP if c in df.columns], errors='ignore')

    # Anonymize doctor names with consistent mapping
    if 'Doktor_Adi' in df.columns:
        unique_docs = df['Doktor_Adi'].unique()
        doc_map = {name: f'Dr_{i+1}' for i, name in enumerate(sorted(unique_docs))}
        df['Doktor_Adi'] = df['Doktor_Adi'].map(doc_map)

    # Replace İşlem No with study IDs
    if 'Islem_No' in df.columns:
        df['Islem_No'] = [f'STUDY_{i+1:04d}' for i in range(len(df))]

    # Coarsen birth date to year only
    if 'Dogum_Tarihi' in df.columns:
        df['Dogum_Tarihi'] = df['Dogum_Tarihi'].dt.year

    return df


def add_diagnosis_columns(df):
    """Split Hasta_Tanilari into structured diagnosis columns."""
    icd_primary = []
    tani_primary = []
    icd_all = []
    tani_all = []
    tani_count = []

    for _, row in df.iterrows():
        parsed = parse_diagnoses(row.get('Hasta_Tanilari', ''))
        if parsed:
            icd_primary.append(parsed[0][0])
            tani_primary.append(parsed[0][1])
            icd_all.append(';'.join(p[0] for p in parsed))
            tani_all.append(';'.join(p[1] for p in parsed))
            tani_count.append(len(parsed))
        else:
            icd_primary.append('')
            tani_primary.append('')
            icd_all.append('')
            tani_all.append('')
            tani_count.append(0)

    df['ICD_Birincil'] = icd_primary
    df['Tani_Birincil'] = tani_primary
    df['ICD_Tum'] = icd_all
    df['Tani_Tum'] = tani_all
    df['Tani_Sayisi'] = tani_count

    return df


def add_derived_fields(df):
    """Add computed columns."""
    # Hour of registration
    df['Basvuru_Saat'] = df['Muracat_Tarihi'].dt.hour

    # Day of week in Turkish
    df['Basvuru_Gun'] = df['Muracat_Tarihi'].dt.dayofweek.map(TURKISH_DAYS)

    # Month and year
    df['Basvuru_Ay'] = df['Muracat_Tarihi'].dt.month
    df['Basvuru_Yil'] = df['Muracat_Tarihi'].dt.year

    # Waiting time (minutes between registration and examination start)
    if 'Muayene_Tarihi' in df.columns:
        delta = (df['Muayene_Tarihi'] - df['Muracat_Tarihi']).dt.total_seconds() / 60
        df['Muayene_Bekleme_dk'] = delta.round(1)

    # Examination duration
    if 'Muayene_Bitis_Tarihi' in df.columns and 'Muayene_Tarihi' in df.columns:
        delta = (df['Muayene_Bitis_Tarihi'] - df['Muayene_Tarihi']).dt.total_seconds() / 60
        df['Muayene_Sure_dk'] = delta.round(1)

    # Age group
    def age_group(age):
        if pd.isna(age):
            return ''
        age = int(age)
        if age <= 17:
            return '0-17'
        elif age <= 39:
            return '18-39'
        elif age <= 64:
            return '40-64'
        else:
            return '65+'
    df['Yas_Grubu'] = df['Yas'].apply(age_group)

    return df


def format_dates_for_export(df):
    """Convert datetime columns to string for clean export."""
    dt_cols = ['Muracat_Tarihi', 'Muayene_Tarihi', 'Muayene_Bitis_Tarihi']
    for col in dt_cols:
        if col in df.columns and pd.api.types.is_datetime64_any_dtype(df[col]):
            df[col] = df[col].dt.strftime('%d.%m.%Y %H:%M:%S')
    return df


def process_for_export(df):
    """Full pipeline: deidentify, add diagnosis cols, add derived fields, format."""
    df = deidentify(df)
    df = add_diagnosis_columns(df)
    df = add_derived_fields(df)
    # Drop original Hasta_Tanilari since it's been split
    df = df.drop(columns=['Hasta_Tanilari'], errors='ignore')
    df = format_dates_for_export(df)
    return df


# ---------- Routes ----------

@app.route('/')
def index():
    return render_template('index.html')


@app.route('/upload', methods=['POST'])
def upload():
    """Handle file upload. Accepts multiple .xls files."""
    files = request.files.getlist('files')
    if not files or all(f.filename == '' for f in files):
        return jsonify({'error': 'Dosya seçilmedi'}), 400

    dfs = []
    filenames = []

    for f in files:
        if not f.filename.lower().endswith('.xls'):
            return jsonify({'error': f'Geçersiz dosya formatı: {f.filename}. Yalnızca .xls dosyaları kabul edilir.'}), 400

        filepath = os.path.join(UPLOAD_DIR, f'{uuid.uuid4().hex}_{f.filename}')
        f.save(filepath)
        try:
            df = read_xls_file(filepath)
            dfs.append(df)
            filenames.append(f.filename)
        except Exception as e:
            return jsonify({'error': f'{f.filename} okunamadı: {str(e)}'}), 400
        finally:
            # Clean up uploaded file immediately
            try:
                os.remove(filepath)
            except OSError:
                pass

    # Concatenate all files
    combined = pd.concat(dfs, ignore_index=True)

    # Parse dates and ages
    combined = parse_dates(combined)
    combined = parse_age(combined)

    # Deduplicate by İşlem No
    before_dedup = len(combined)
    combined = combined.drop_duplicates(subset=['Islem_No'], keep='first')
    combined = combined.reset_index(drop=True)
    dupes_removed = before_dedup - len(combined)

    # Store in memory
    data_store['raw_df'] = combined
    data_store['file_count'] = len(filenames)

    # Compute summary
    summary = {
        'total_rows': len(combined),
        'duplicates_removed': dupes_removed,
        'file_count': len(filenames),
        'filenames': filenames,
        'departments': sorted(combined['Birim_Adi'].dropna().unique().tolist()),
        'date_min': combined['Muracat_Tarihi'].min().strftime('%d.%m.%Y') if pd.notna(combined['Muracat_Tarihi'].min()) else '',
        'date_max': combined['Muracat_Tarihi'].max().strftime('%d.%m.%Y') if pd.notna(combined['Muracat_Tarihi'].max()) else '',
        'sex_values': sorted(combined['Cinsiyet'].dropna().unique().tolist()),
        'triage_values': sorted(combined['Triaj'].dropna().unique().tolist()),
        'patient_types': sorted(combined['Hasta_Turu'].dropna().unique().tolist()),
        'case_types': sorted(combined['Vaka_Turu'].dropna().unique().tolist()),
        'age_min': int(combined['Yas'].min()),
        'age_max': int(combined['Yas'].max()),
    }

    return jsonify(summary)


@app.route('/filter', methods=['POST'])
def filter_data():
    """Apply filters and return preview + stats."""
    if data_store['raw_df'] is None:
        return jsonify({'error': 'Önce dosya yükleyin'}), 400

    filters = request.get_json() or {}
    filtered = apply_filters(data_store['raw_df'], filters)

    if len(filtered) == 0:
        return jsonify({
            'total': 0,
            'preview': [],
            'stats': {}
        })

    # Process for preview (de-identified)
    preview_df = process_for_export(filtered.head(20))
    preview_cols = preview_df.columns.tolist()
    preview_rows = preview_df.fillna('').values.tolist()

    # Compute stats on filtered data
    stats = {}
    stats['age_mean'] = round(filtered['Yas'].mean(), 1)
    stats['age_median'] = int(filtered['Yas'].median())

    sex_dist = filtered['Cinsiyet'].value_counts().to_dict()
    stats['sex_distribution'] = sex_dist

    # Top 10 diagnoses
    all_diags = []
    for diag_str in filtered['Hasta_Tanilari']:
        parsed = parse_diagnoses(diag_str)
        for icd, desc in parsed:
            all_diags.append(f'{icd} - {desc}')
    if all_diags:
        diag_series = pd.Series(all_diags)
        top_diags = diag_series.value_counts().head(10).to_dict()
        stats['top_diagnoses'] = top_diags
    else:
        stats['top_diagnoses'] = {}

    return jsonify({
        'total': len(filtered),
        'columns': preview_cols,
        'preview': preview_rows,
        'stats': stats
    })


@app.route('/search_icd', methods=['POST'])
def search_icd():
    """Search diagnosis descriptions in the dataset for matching ICD codes."""
    if data_store['raw_df'] is None:
        return jsonify({'error': 'Önce dosya yükleyin'}), 400

    query = (request.get_json() or {}).get('query', '').strip().lower()
    if not query or len(query) < 2:
        return jsonify({'results': []})

    # Collect all unique ICD code + description pairs from the data
    seen = {}
    for diag_str in data_store['raw_df']['Hasta_Tanilari']:
        for icd, desc in parse_diagnoses(diag_str):
            key = icd
            if key and key not in seen:
                seen[key] = desc

    # Filter by query (search in description and code)
    results = []
    for icd, desc in seen.items():
        if query in desc.lower() or query in icd.lower():
            results.append({'icd': icd, 'description': desc})

    results.sort(key=lambda x: x['icd'])
    return jsonify({'results': results[:50]})


@app.route('/export', methods=['POST'])
def export():
    """Export filtered data as CSV or XLSX."""
    if data_store['raw_df'] is None:
        return jsonify({'error': 'Önce dosya yükleyin'}), 400

    payload = request.get_json() or {}
    filters = payload.get('filters', {})
    fmt = payload.get('format', 'csv')

    filtered = apply_filters(data_store['raw_df'], filters)
    if len(filtered) == 0:
        return jsonify({'error': 'Filtrelere uyan veri bulunamadı'}), 400

    exported = process_for_export(filtered)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')

    if fmt == 'xlsx':
        filename = f'arastirma_export_{timestamp}.xlsx'
        filepath = os.path.join(EXPORT_DIR, filename)
        exported.to_excel(filepath, index=False, engine='openpyxl')
    else:
        filename = f'arastirma_export_{timestamp}.csv'
        filepath = os.path.join(EXPORT_DIR, filename)
        exported.to_csv(filepath, index=False, encoding='utf-8-sig')

    return send_file(filepath, as_attachment=True, download_name=filename)


# ---------- Profile Routes ----------

@app.route('/profiles', methods=['GET'])
def list_profiles():
    """List saved filter profiles."""
    profiles = []
    for fname in sorted(os.listdir(PROFILE_DIR)):
        if fname.endswith('.json'):
            fpath = os.path.join(PROFILE_DIR, fname)
            try:
                with open(fpath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                profiles.append({
                    'name': data.get('name', fname),
                    'filename': fname
                })
            except (json.JSONDecodeError, OSError):
                pass
    return jsonify({'profiles': profiles})


@app.route('/profiles/save', methods=['POST'])
def save_profile():
    """Save current filter configuration as a named profile."""
    payload = request.get_json() or {}
    name = payload.get('name', '').strip()
    filters = payload.get('filters', {})

    if not name:
        return jsonify({'error': 'Profil adı gerekli'}), 400

    safe_name = re.sub(r'[^\w\s-]', '', name).strip().replace(' ', '_')
    filename = f'{safe_name}.json'
    filepath = os.path.join(PROFILE_DIR, filename)

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump({'name': name, 'filters': filters}, f, ensure_ascii=False, indent=2)

    return jsonify({'message': f'Profil kaydedildi: {name}', 'filename': filename})


@app.route('/profiles/load/<filename>', methods=['GET'])
def load_profile(filename):
    """Load a saved filter profile."""
    filepath = os.path.join(PROFILE_DIR, filename)
    if not os.path.isfile(filepath):
        return jsonify({'error': 'Profil bulunamadı'}), 404

    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    return jsonify(data)


@app.route('/profiles/delete/<filename>', methods=['DELETE'])
def delete_profile(filename):
    """Delete a saved filter profile."""
    filepath = os.path.join(PROFILE_DIR, filename)
    if os.path.isfile(filepath):
        os.remove(filepath)
    return jsonify({'message': 'Profil silindi'})


if __name__ == '__main__':
    app.run(debug=True, port=5000)
