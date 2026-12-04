"""PDF route (NCDC, NIHSA, NiMet, DTM): extract -> fixed template -> checks -> HUMAN REVIEW before publishing.
Rows are written with status='raw'; the Atlas only reads status='published'. A reviewer flips the status."""
import re, sqlite3
TEMPLATE = ("disease", "epi_week", "year", "state", "suspected", "confirmed", "deaths")

def extract_tables(pdf_path):
    """Plug in pdfplumber / camelot, plus an LLM pass for messy tables. Must return rows matching TEMPLATE."""
    raise NotImplementedError("implement with your PDF parser; keep output as TEMPLATE rows")

def validate(rows, pdf_total):
    """Guardrail: sum of extracted rows must equal the total printed in the PDF."""
    got = sum(r["suspected"] for r in rows)
    if got != pdf_total: raise ValueError(f"extracted {got} != PDF total {pdf_total}: send to review")

def match_state(c, name, source):
    r = c.execute("select area_code from area_alias where alias=? and source=?", (name.strip(), source)).fetchone()
    if r: return r[0]
    c.execute("insert into alias_review_queue values(?,?,date('now'))", (name, source))  # never guess
    return None
