"""
Tableau TWB extractor — upload log and datasources/fields.
Upload .twb/.twbx → log upload → parse (lookup-table-driven) → append to CSVs → show two tabs.
"""

import csv
import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path

import streamlit as st
from lxml import etree

OUTPUT_DIR = Path("data")
UPLOAD_LOG_PATH = OUTPUT_DIR / "upload_log.csv"
DATASOURCES_FIELDS_PATH = OUTPUT_DIR / "datasources_and_fields.csv"
LOOKUP_TABLE_PATH = OUTPUT_DIR / "lookup_table.csv"

UPLOAD_LOG_HEADER = ["upload_id", "filename", "username", "datetime_uploaded"]
DATASOURCES_FIELDS_HEADER = ["upload_id", "datasource_caption", "field_name", "datatype"]


# -----------------------------------------------------------------------------
# CSV helpers
# -----------------------------------------------------------------------------

def _ensure_dir() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


def _ensure_csv(path: Path, header: list[str]) -> None:
    _ensure_dir()
    if not path.exists():
        path.write_text("", encoding="utf-8")
    with open(path, "r", encoding="utf-8", newline="") as f:
        first = f.read(1)
    if first == "" or first.isspace():
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(header)


def append_upload_log(upload_id: str, filename: str, username: str = "TBD") -> None:
    _ensure_csv(UPLOAD_LOG_PATH, UPLOAD_LOG_HEADER)
    with open(UPLOAD_LOG_PATH, "a", encoding="utf-8", newline="") as f:
        csv.writer(f).writerow([
            upload_id,
            filename,
            username,
            datetime.now(timezone.utc).isoformat(),
        ])


def append_datasources_and_fields(rows: list[dict]) -> None:
    if not rows:
        return
    _ensure_csv(DATASOURCES_FIELDS_PATH, DATASOURCES_FIELDS_HEADER)
    with open(DATASOURCES_FIELDS_PATH, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=DATASOURCES_FIELDS_HEADER)
        w.writerows(rows)


def next_upload_id() -> str:
    _ensure_csv(UPLOAD_LOG_PATH, UPLOAD_LOG_HEADER)
    try:
        with open(UPLOAD_LOG_PATH, "r", encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            ids = [int(r["upload_id"]) for r in reader if r.get("upload_id", "").strip().isdigit()]
        return str(max(ids) + 1) if ids else "1"
    except (ValueError, KeyError):
        return "1"


# -----------------------------------------------------------------------------
# Lookup table
# -----------------------------------------------------------------------------

def _default_lookup_rules() -> list[dict]:
    return [
        {
            "term": "datasource",
            "xpath": "./*[local-name()='datasources']/*[local-name()='datasource']",
            "allowed_attributes": ["caption", "name"],
            "output_columns": ["datasource_caption"],
        },
        {
            "term": "field_physical",
            "xpath": "./*[local-name()='columns']/*[local-name()='column']",
            "allowed_attributes": ["name", "datatype", "ordinal"],
            "output_columns": ["field_name", "datatype"],
        },
        {
            "term": "field_calculated",
            "xpath": "./*[local-name()='column'][*[local-name()='calculation']]",
            "allowed_attributes": ["caption", "name", "datatype"],
            "output_columns": ["field_name", "datatype"],
        },
    ]


def load_lookup_table() -> list[dict]:
    if not LOOKUP_TABLE_PATH.exists():
        return _default_lookup_rules()
    rules: list[dict] = []
    with open(LOOKUP_TABLE_PATH, "r", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            term = (row.get("term") or "").strip()
            xpath = (row.get("xpath") or "").strip()
            allowed = (row.get("allowed_attributes") or "").strip().replace(" ", "")
            out_cols = (row.get("output_columns") or "").strip().replace(" ", "")
            if term and xpath:
                rules.append({
                    "term": term,
                    "xpath": xpath,
                    "allowed_attributes": [a for a in allowed.split(",") if a],
                    "output_columns": [c for c in out_cols.split(",") if c],
                })
    return rules if rules else _default_lookup_rules()


# -----------------------------------------------------------------------------
# TWB extraction
# -----------------------------------------------------------------------------

def extract_twb_bytes(file_name: str, file_bytes: bytes) -> tuple[str, bytes]:
    """Return (effective_twb_name, twb_bytes). .twb as-is; .twbx unzipped to .twb."""
    name_lower = file_name.lower()
    if name_lower.endswith(".twb"):
        return (file_name, file_bytes)
    if name_lower.endswith(".twbx"):
        with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as zf:
            twb_names = [n for n in zf.namelist() if n.lower().endswith(".twb")]
        if not twb_names:
            raise ValueError("No .twb file found inside the .twbx archive.")
        chosen = min(twb_names, key=lambda n: (len(n), n))
        with zipfile.ZipFile(io.BytesIO(file_bytes), "r") as zf:
            twb_bytes = zf.read(chosen)
        return (chosen, twb_bytes)
    raise ValueError(f"Unsupported file type. Use .twb or .twbx (got: {file_name}).")


# -----------------------------------------------------------------------------
# Parsing (lookup-table-driven)
# -----------------------------------------------------------------------------

def parse_datasources_and_fields(twb_bytes: bytes, upload_id: str) -> list[dict]:
    """
    Parse TWB using lookup table. Only nodes matching a term's xpath are parsed;
    only allowed_attributes are read; output_columns filled. Returns list of
    {upload_id, datasource_caption, field_name, datatype}.
    """
    root = etree.fromstring(twb_bytes)
    rules = {r["term"]: r for r in load_lookup_table()}

    out_rows: list[dict] = []
    ds_rule = rules.get("datasource")
    fp_rule = rules.get("field_physical")
    fc_rule = rules.get("field_calculated")

    if not ds_rule:
        return out_rows

    datasource_nodes = root.xpath(ds_rule["xpath"])

    for ds_node in datasource_nodes:
        datasource_caption = ""
        if "caption" in ds_rule["allowed_attributes"]:
            datasource_caption = (ds_node.get("caption") or "").strip()
        if not datasource_caption and "name" in ds_rule["allowed_attributes"]:
            datasource_caption = (ds_node.get("name") or "").strip()

        if fp_rule:
            relations = ds_node.xpath(".//*[local-name()='relation']")
            for rel in relations:
                for col in rel.xpath(fp_rule["xpath"]):
                    allowed = fp_rule["allowed_attributes"]
                    field_name = (col.get("name") or "").strip() if "name" in allowed else ""
                    datatype = (col.get("datatype") or "").strip() if "datatype" in allowed else ""
                    out_rows.append({
                        "upload_id": upload_id,
                        "datasource_caption": datasource_caption,
                        "field_name": field_name,
                        "datatype": datatype,
                    })

        if fc_rule:
            for col in ds_node.xpath(fc_rule["xpath"]):
                allowed = fc_rule["allowed_attributes"]
                field_name = (col.get("caption") or col.get("name") or "").strip()
                datatype = (col.get("datatype") or "").strip() if "datatype" in allowed else ""
                out_rows.append({
                    "upload_id": upload_id,
                    "datasource_caption": datasource_caption,
                    "field_name": field_name,
                    "datatype": datatype,
                })

    return out_rows


# -----------------------------------------------------------------------------
# Streamlit UI
# -----------------------------------------------------------------------------

def main() -> None:
    st.set_page_config(page_title="Tableau TWB Extractor", layout="wide")
    st.title("Tableau TWB Extractor")
    st.caption("Upload a .twb or .twbx to log the file and extract datasources and fields.")

    uploaded = st.file_uploader("Choose a .twb or .twbx file", type=["twb", "twbx"])

    if uploaded:
        file_name = uploaded.name
        file_bytes = uploaded.read()
        try:
            twb_name, twb_bytes = extract_twb_bytes(file_name, file_bytes)
        except ValueError as e:
            st.error(str(e))
            return
        upload_id = next_upload_id()
        append_upload_log(upload_id, file_name)
        try:
            rows = parse_datasources_and_fields(twb_bytes, upload_id)
        except etree.XMLSyntaxError as e:
            st.error(f"Invalid XML in workbook: {e}")
            return
        except Exception as e:
            st.error(f"Parse error: {e}")
            return
        append_datasources_and_fields(rows)
        st.success(f"Uploaded **{twb_name}** as upload_id **{upload_id}** ({len(rows)} field rows).")

    _ensure_dir()
    tab1, tab2 = st.tabs(["Upload log", "Data sources & fields"])

    with tab1:
        if UPLOAD_LOG_PATH.exists():
            with open(UPLOAD_LOG_PATH, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                log_rows = list(reader)
            if log_rows:
                st.dataframe(log_rows, use_container_width=True, hide_index=True)
            else:
                st.info("No uploads yet.")
        else:
            st.info("No upload log yet. Upload a workbook to create it.")

    with tab2:
        if DATASOURCES_FIELDS_PATH.exists():
            with open(DATASOURCES_FIELDS_PATH, "r", encoding="utf-8", newline="") as f:
                reader = csv.DictReader(f)
                df_rows = list(reader)
            if df_rows:
                st.dataframe(df_rows, use_container_width=True, hide_index=True)
            else:
                st.info("No datasource/field rows yet.")
        else:
            st.info("No data yet. Upload a workbook to populate this table.")


if __name__ == "__main__":
    main()
