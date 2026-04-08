"""Generate a test .xls file matching Fonet HBYS export format."""
import xlrd
import struct
import io

# We need to create a genuine .xls (BIFF) file. xlrd only reads.
# Use xlwt to write .xls format.
try:
    import xlwt
except ImportError:
    import subprocess, sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "xlwt"])
    import xlwt

wb = xlwt.Workbook(encoding='utf-8')
ws = wb.add_sheet('Sheet1')

headers = [
    "Organizasyon", "TC Kimlik No", "İşlem No", "Telefon No", "Adı Soyadı",
    "Cinsiyet", "Yaş", "Doğum Tarihi", "Müracat Tarihi", "Muayene Tarihi",
    "Muayene Bitiş Tarihi", "Muayene Durumu", "Birim Adı", "Doktor Adı",
    "Doktor Uzmanlık", "Hasta Türü", "Hasta Tanıları", "Mhrs", "Sevk Tipi",
    "Muayene Tipi", "Kabul Şekli", "Vaka Türü", "Triaj", "Taburcu Tipi",
    "Adres", "İl", "İlçe"
]

for col, h in enumerate(headers):
    ws.write(0, col, h)

# Test data rows
rows = [
    ["Uşak Eğitim ve Araştırma Hastanesi", "12345678901", "ACL-2026-000001", "05551234567",
     "Ahmet Yılmaz", "Erkek", "63", "01.05.1963 00:00:00", "15.01.2026 08:30:00",
     "15.01.2026 09:15:00", "15.01.2026 09:45:00", "6100", "Acil Polikliniği",
     "Dr. Mehmet Öz", "Acil Tıp", "Ayaktan",
     "R51-Baş ağrısı,J06.9-Akut üst solunum yolu enfeksiyonu, tanımlanmamış",
     "0", "", "Acil", "Normal", "Acil", "Sarı", "Yok",
     "Cumhuriyet Mah. Atatürk Cad. No:5", "UŞAK", "MERKEZ"],

    ["Uşak Eğitim ve Araştırma Hastanesi", "98765432109", "ACL-2026-000002", "05559876543",
     "Fatma Demir", "Kadın", "45", "12.08.1981 00:00:00", "15.01.2026 10:00:00",
     "15.01.2026 10:30:00", "15.01.2026 11:00:00", "6100", "Acil Polikliniği",
     "Dr. Ayşe Kara", "Acil Tıp", "Ayaktan",
     "N20.0-Böbrek taşı,N23-Renal kolik, tanımlanmamış,R10.1-Üst karın ağrısı",
     "1", "", "Normal", "Normal", "Normal", "Yeşil", "Yok",
     "İstiklal Mah. No:12", "UŞAK", "EŞME"],

    ["Uşak Eğitim ve Araştırma Hastanesi", "11122233344", "ACL-2026-000003", "05551112233",
     "Ali Kaya", "Erkek", "8", "15.03.2018 00:00:00", "16.01.2026 14:20:00",
     "16.01.2026 15:00:00", "16.01.2026 15:20:00", "6100", "Çocuk Polikliniği",
     "Dr. Mehmet Öz", "Çocuk Sağlığı", "Ayaktan",
     "J06.9-Akut üst solunum yolu enfeksiyonu, tanımlanmamış",
     "0", "", "Normal", "Normal", "Normal", "", "Yok",
     "Kemalöz Mah. No:8", "UŞAK", "MERKEZ"],

    ["Uşak Eğitim ve Araştırma Hastanesi", "55566677788", "ACL-2026-000004", "05555556677",
     "Zeynep Aksoy", "Kadın", "72", "20.11.1953 00:00:00", "16.01.2026 22:45:00",
     "16.01.2026 23:10:00", "17.01.2026 00:30:00", "6100", "Acil Polikliniği",
     "Dr. Ayşe Kara", "Acil Tıp", "Yatan",
     "I21.9-Akut miyokard enfarktüsü, tanımlanmamış",
     "0", "", "Acil", "Normal", "Acil", "Kırmızı", "Yok",
     "Ünalan Mah. No:3", "UŞAK", "MERKEZ"],

    ["Uşak Eğitim ve Araştırma Hastanesi", "99988877766", "ACL-2026-000005", "05559998887",
     "Mustafa Çelik", "Erkek", "30", "05.06.1996 00:00:00", "17.01.2026 03:15:00",
     "17.01.2026 03:45:00", "17.01.2026 04:15:00", "6100", "Acil Polikliniği",
     "Dr. Mehmet Öz", "Acil Tıp", "Ayaktan",
     "M79.99-Yumuşak doku bozukluğu, tanımlanmamış, yer tanımlanmamış ,R42-Baş dönmesi (Vertigo)",
     "0", "", "Acil", "Normal", "Trafik Kazası", "Sarı", "Yok",
     "Fevzi Çakmak Mah. No:15", "UŞAK", "BANAZ"],

    # Duplicate of row 1 (same İşlem No) to test dedup
    ["Uşak Eğitim ve Araştırma Hastanesi", "12345678901", "ACL-2026-000001", "05551234567",
     "Ahmet Yılmaz", "Erkek", "63", "01.05.1963 00:00:00", "15.01.2026 08:30:00",
     "15.01.2026 09:15:00", "15.01.2026 09:45:00", "6100", "Acil Polikliniği",
     "Dr. Mehmet Öz", "Acil Tıp", "Ayaktan",
     "R51-Baş ağrısı,J06.9-Akut üst solunum yolu enfeksiyonu, tanımlanmamış",
     "0", "", "Acil", "Normal", "Acil", "Sarı", "Yok",
     "Cumhuriyet Mah. Atatürk Cad. No:5", "UŞAK", "MERKEZ"],

    # Günübirlik patient
    ["Uşak Eğitim ve Araştırma Hastanesi", "44433322211", "ACL-2026-000006", "05554443322",
     "Hülya Şen", "Kadın", "55", "10.04.1971 00:00:00", "18.01.2026 09:00:00",
     "18.01.2026 09:30:00", "18.01.2026 12:00:00", "6100", "Göz Polikliniği",
     "Dr. Can Yıldız", "Göz Hastalıkları", "Günübirlik",
     "H25.1-Yaşlılık nükleer katarakt",
     "0", "", "Normal", "Normal", "Normal", "", "Yok",
     "Durak Mah. No:22", "UŞAK", "SİVASLI"],
]

for row_idx, row in enumerate(rows):
    for col_idx, val in enumerate(row):
        ws.write(row_idx + 1, col_idx, val)

wb.save('/home/nysthretha/data_extraction_tool/test_data.xls')
print(f"Created test_data.xls with {len(rows)} rows (including 1 duplicate)")
