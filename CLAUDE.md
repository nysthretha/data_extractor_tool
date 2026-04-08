# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What This Is

A local web application for extracting, filtering, de-identifying, and exporting research data from Fonet HBYS (Hospital Information System) `.xls` export files. Single-user, no auth, no cloud. Turkish language interface.

## Running

```bash
source venv/bin/activate
python app.py              # serves at http://localhost:5000
```

## Testing

```bash
source venv/bin/activate
python create_test_data.py  # generates test_data.xls with 7 rows (1 duplicate)
python test_backend.py      # runs all backend data processing tests
```

## Architecture

- **app.py** — Flask backend. All data processing, routes, and in-memory data store in one file. Key sections:
  - `read_xls_file()` — reads Fonet .xls via xlrd (genuine BIFF format, not xlsx)
  - `parse_diagnoses()` — splits `Hasta Tanıları` field using `,(?=[A-Z]\d)` regex to handle commas within diagnosis descriptions
  - `apply_filters()` — applies all filter criteria, returns filtered DataFrame
  - `deidentify()` — strips PII columns, pseudonymizes doctors/transaction IDs, coarsens birth dates
  - `add_diagnosis_columns()` / `add_derived_fields()` — create structured output columns
  - `process_for_export()` — full pipeline: deidentify → diagnoses → derived fields → format dates
  - `data_store` dict holds the in-memory DataFrame (single-user, no database)

- **templates/index.html** — single-page UI served by Flask
- **static/app.js** — frontend logic (upload, filters, preview, export, profiles)
- **static/style.css** — dark theme styling

## Key Domain Details

- Input files have 27 columns with Turkish headers; internally mapped to ASCII-safe names in `COLUMNS` list
- Date format is `DD.MM.YYYY HH:MM:SS` — always parse with `dayfirst=True`
- Diagnosis field contains comma-separated `ICD_CODE-Description` pairs where descriptions themselves may contain commas. The split regex `,(?=[A-Z]\d)` is critical and must not be changed to naive comma splitting.
- De-identification is mandatory before any data leaves the app (preview or export)
- CSV exports use UTF-8 with BOM (`utf-8-sig`) for Excel/Turkish character compatibility

## API Endpoints

- `POST /upload` — multipart file upload, returns summary JSON
- `POST /filter` — accepts filter JSON, returns preview rows + stats
- `POST /search_icd` — searches diagnosis descriptions in loaded data
- `POST /export` — returns CSV or XLSX file download
- `GET/POST/DELETE /profiles/*` — saved filter profile CRUD
