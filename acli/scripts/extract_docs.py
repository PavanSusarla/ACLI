import os

from docx import Document
from pypdf import PdfReader

src = r"C:\Users\DELL\.cline\data\workspaces\chat\acli\docs\source"
out = r"C:\Users\DELL\.cline\data\workspaces\chat\acli\docs\analysis\extracted"
os.makedirs(out, exist_ok=True)


def extract_docx(path, out_path):
    doc = Document(path)
    parts = []
    for p in doc.paragraphs:
        if p.text.strip():
            parts.append(p.text)
    for t in doc.tables:
        parts.append("[TABLE]")
        for row in t.rows:
            cells = [c.text.replace("\n", " / ") for c in row.cells]
            parts.append(" | ".join(cells))
        parts.append("[/TABLE]")
    text = "\n".join(parts)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return len(text)


def extract_pdf(path, out_path):
    reader = PdfReader(path)
    parts = []
    for i, page in enumerate(reader.pages):
        parts.append(f"--- PAGE {i + 1} ---")
        parts.append(page.extract_text() or "")
    text = "\n".join(parts)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(text)
    return len(text)


for fname in sorted(os.listdir(src)):
    fpath = os.path.join(src, fname)
    base = os.path.splitext(fname)[0]
    out_path = os.path.join(out, base + ".txt")
    try:
        if fname.lower().endswith(".docx"):
            n = extract_docx(fpath, out_path)
            print(f"DOCX {fname}: {n} chars -> {out_path}")
        elif fname.lower().endswith(".pdf"):
            n = extract_pdf(fpath, out_path)
            print(f"PDF {fname}: {n} chars -> {out_path}")
        else:
            print(f"SKIP {fname}")
    except Exception as e:
        print(f"ERR {fname}: {e}")
