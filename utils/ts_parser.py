import io
from typing import Dict, List, Optional, Tuple
import pandas as pd
from rapidfuzz import fuzz, process

# Canonical fields we want to end up with:
CANON = {
    "date": ["date", "work date", "day", "timesheet date", "dt"],
    "employee": ["employee","employee id", "employee name", "name", "resource", "consultant"],
    "client": ["client", "customer", "account", "client employee id"],
    "project": ["project", "assignment", "engagement", "proj"],
    "task": ["task", "activity", "description", "work item"],
    "hours": ["hours", "hrs", "total hours", "worked hours", "time", "no. of hours"],
    "hourly_rate": ["hourly rate", "rate", "bill rate", "per hour"],
    "billable": ["billable", "is billable", "billable?"],
    "notes": ["notes", "remarks", "comments", "note"],
}

def _best_map_column(col: str) -> Optional[str]:
    col_l = str(col).strip().lower()
    best_key = None
    best_score = 0
    for canon_key, variants in CANON.items():
        match, score, _ = process.extractOne(col_l, variants, scorer=fuzz.token_set_ratio)
        if score > best_score and score >= 75:
            best_score = score
            best_key = canon_key
    return best_key

def _coerce_types(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()

    # date
    if "date" in out.columns:
        out["date"] = pd.to_datetime(out["date"], errors="coerce").dt.date

    # hours
    if "hours" in out.columns:
        out["hours"] = pd.to_numeric(out["hours"], errors="coerce")

    # hourly_rate
    if "hourly_rate" in out.columns:
        out["hourly_rate"] = pd.to_numeric(out["hourly_rate"], errors="coerce")

    # billable
    if "billable" in out.columns:
        out["billable"] = out["billable"].astype(str).str.strip().str.lower().map({
            "true": True, "yes": True, "y": True, "1": True,
            "false": False, "no": False, "n": False, "0": False
        }).fillna(True)

    # fill defaults
    for col, default in {
        "client": "Unknown",
        "project": "General",
        "task": "",
        "hourly_rate": 0.0,
        "billable": True,
        "notes": ""
    }.items():
        if col in out.columns:
            out[col] = out[col].fillna(default)
        else:
            out[col] = default

    # Required fields: date, employee, hours
    required = ["date", "employee", "hours"]
    out = out.dropna(subset=[c for c in required if c in out.columns])

    return out

def parse_excel_like(file_bytes: bytes, sheet_names: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Adaptive parser: handles varying headers, extra rows, multiple sheets.
    """
    try:
        xls = pd.ExcelFile(io.BytesIO(file_bytes))
        names = sheet_names or xls.sheet_names
        frames = []
        for s in names:
            df = pd.read_excel(xls, sheet_name=s, header=None)
            # Heuristic: find header row (row with max non-null cells)
            nn_counts = df.notna().sum(axis=1)
            header_idx = nn_counts.idxmax()
            df.columns = df.iloc[header_idx].astype(str).fillna("").tolist()
            df = df.iloc[header_idx+1:].reset_index(drop=True)
            df = df.dropna(how="all")

            # Map columns
            mapped = {}
            for col in df.columns:
                mk = _best_map_column(col)
                if mk:
                    mapped[col] = mk
            df = df.rename(columns=mapped)
            keep = [c for c in [
                "date","employee_id","employee_name","client","client_employee_id", "project","reporting_manager_email","task","hours","hourly_rate","billable","notes"
            ] if c in df.columns]
            if keep:
                df = df[keep]
                frames.append(df)
        if not frames:
            return pd.DataFrame(columns=["date","employee_id","employee_name","client","client_employee_id", "project","reporting_manager_email","task","hours","hourly_rate","billable","notes"])
        combined = pd.concat(frames, ignore_index=True)
        combined = _coerce_types(combined)
        combined = combined.dropna(subset=["date","employee_id","hours"])
        combined = combined.drop_duplicates()
        return combined
    except Exception:
        # Fallback: try single read with header=0 and map
        try:
            df = pd.read_excel(io.BytesIO(file_bytes))
            mapped = {}
            for col in df.columns:
                mk = _best_map_column(col)
                if mk:
                    mapped[col] = mk
            df = df.rename(columns=mapped)
            keep = [c for c in ["date","employee_id","employee_name","client","client_employee_id", "project","reporting_manager_email","task","hours","hourly_rate","billable","notes"] if c in df.columns]
            df = df[keep]
            df = _coerce_types(df)
            df = df.dropna(subset=["date","employee_id","hours"]).drop_duplicates()
            return df
        except Exception:
            return pd.DataFrame(columns=["date","employee_id","employee_name","client","client_employee_id", "project","reporting_manager_email","task","hours","hourly_rate","billable","notes"])

def parse_csv_like(file_bytes: bytes) -> pd.DataFrame:
    try:
        df = pd.read_csv(io.BytesIO(file_bytes))
        mapped = {}
        for col in df.columns:
            mk = _best_map_column(col)
            if mk:
                mapped[col] = mk
        df = df.rename(columns=mapped)
        keep = [c for c in ["date","employee_id","employee_name","client","client_employee_id", "project","reporting_manager_email","task","hours","hourly_rate","billable","notes"] if c in df.columns]
        df = df[keep]
        df = _coerce_types(df)
        df = df.dropna(subset=["date","employee_id","hours"]).drop_duplicates()
        return df
    except Exception:
        return pd.DataFrame(columns=["date","employee_id","employee_name","client","client_employee_id", "project","reporting_manager_email","task","hours","hourly_rate","billable","notes"])
