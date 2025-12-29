import tempfile
from docx import Document
import pdfplumber

def extract_text(file_bytes, file_type="pdf"):
    """
    Extract text from PDF, DOCX, or TXT files.
    file_type can be 'pdf', 'docx', or 'txt'.
    """

    text = ""

    try:
        # Create a temporary file
        with tempfile.NamedTemporaryFile(delete=False, suffix=f".{file_type}") as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        # PDF Extraction
        if file_type == "pdf":
            with pdfplumber.open(tmp_path) as pdf:
                pages = [page.extract_text() or "" for page in pdf.pages]
                text = "\n".join(pages)

        # DOCX Extraction
        elif file_type == "docx":
            doc = Document(tmp_path)
            text = "\n".join([para.text for para in doc.paragraphs])

        # TXT Extraction
        elif file_type == "txt":
            with open(tmp_path, "r", encoding='utf-8', errors='ignore') as f:
                text = f.read()

        return text.strip()

    except Exception as e:
        return f"Extraction failed: {str(e)}"
