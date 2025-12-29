import io
import zipfile
from typing import Dict, Any, List
import pandas as pd

# A super-light in-memory “store” (Streamlit session_state will hold the data)
class MemoryStore:
    def __init__(self):
        self.cache: Dict[str, Any] = {}

    def set(self, key: str, value: Any):
        self.cache[key] = value

    def get(self, key: str, default=None):
        return self.cache.get(key, default)

def dataframe_to_excel_bytes(df: pd.DataFrame, sheet_name="Sheet1") -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name=sheet_name)
    return buf.getvalue()

def files_to_zip_bytes(files: List[tuple]) -> bytes:
    """
    files: list of tuples (arcname, bytes_content)
    """
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for arcname, content in files:
            zf.writestr(arcname, content)
    return buf.getvalue()
