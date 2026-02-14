# Tableau TWB Extractor

A minimal Streamlit app: upload a Tableau workbook (`.twb` or `.twbx`), log the upload, and extract **data sources and data fields** into CSVs. Parsing is driven by a **lookup table** — only XML nodes matching a term in that table are parsed; only allowed attributes are read; otherwise values are left blank.

## Setup

1. **Create and activate a virtual environment** (recommended):

   ```bash
   python -m venv .venv
   # Windows
   .venv\Scripts\activate
   # macOS/Linux
   source .venv/bin/activate
   ```

2. **Install dependencies**:

   ```bash
   pip install -r requirements.txt
   ```

3. **Run the app**:

   ```bash
   streamlit run app.py
   ```

4. Open the URL shown (e.g. `http://localhost:8501`) and upload a `.twb` or `.twbx` file.

## Tables (CSVs)

All files live under `data/`:

| File | Purpose |
|------|---------|
| `upload_log.csv` | One row per upload: `upload_id`, `filename`, `username`, `datetime_uploaded`. |
| `datasources_and_fields.csv` | One row per field: `upload_id`, `datasource_caption`, `field_name`, `datatype`. Linked to uploads by `upload_id` only. |
| `lookup_table.csv` | Allow-list for parsing: `term`, `xpath`, `allowed_attributes`, `output_columns`. Only nodes matching a term’s XPath are parsed; only listed attributes are read. A default file is shipped; you can add rows as you validate new patterns. |

## Flow

1. User uploads a `.twb` or `.twbx`.
2. App generates a new `upload_id` (e.g. max existing + 1), appends one row to `upload_log.csv`.
3. TWB bytes are extracted (`.twbx` is unzipped to the contained `.twb`).
4. Lookup table is loaded; the TWB is parsed only where a node matches a term (datasource, field_physical, field_calculated by default). Only allowed attributes are used; output columns are filled accordingly.
5. Parsed rows are appended to `datasources_and_fields.csv`.
6. UI shows two tabs: **Upload log** and **Data sources & fields**, each displaying the corresponding CSV.

## Lookup table behaviour

- **Parse only when term matches**: If a node does not match any term’s XPath, its values are left blank (we don’t guess).
- **Allowed attributes only**: For each term, only the attributes listed in `allowed_attributes` are read; any other attribute is left blank.
- Default terms: `datasource` (workbook datasources → caption), `field_physical` (relation columns → name, datatype), `field_calculated` (datasource column with calculation → caption/name, datatype).

## .twbx behaviour

If the `.twbx` contains more than one `.twb`, the app chooses the one with the **shortest path name**; ties are broken by (length, path).

## Tech stack

- Python 3.10+
- **Streamlit** — UI and file upload.
- **lxml** — XML parsing and XPath.
