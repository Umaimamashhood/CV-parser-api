"""
cv_parser.py
────────────
Reads CV files (PDF, DOCX, TXT) and returns clean structured data.

PDF reading tries 3 libraries — pdfplumber, PyMuPDF, PyPDF2 — and picks
whichever extracted the most text. This handles different PDF types.

After extraction, sends text to Groq AI which reads it like a human
and returns structured JSON. Then _sanitise() cleans every field so
downstream code never hits None values inside lists.
"""

import json
from pathlib import Path
from llm import ask_json


# ── Text Extraction ───────────────────────────────────────────────────────────

def _try_pdfplumber(path: str) -> str:
    try:
        import pdfplumber
        text = ""
        with pdfplumber.open(path) as pdf:
            for page in pdf.pages:
                t = page.extract_text()
                if t:
                    text += t + "\n"
        return text.strip()
    except Exception:
        return ""


def _try_pymupdf(path: str) -> str:
    try:
        import fitz
        doc  = fitz.open(path)
        text = "".join(page.get_text() + "\n" for page in doc)
        doc.close()
        return text.strip()
    except Exception:
        return ""


def _try_pypdf2(path: str) -> str:
    try:
        import PyPDF2
        text = ""
        with open(path, "rb") as f:
            for page in PyPDF2.PdfReader(f).pages:
                t = page.extract_text()
                if t:
                    text += t + "\n"
        return text.strip()
    except Exception:
        return ""


def read_pdf(path: str) -> str:
    """Try all 3 PDF libraries — use whichever gets most text."""
    results = {
        "pdfplumber": _try_pdfplumber(path),
        "pymupdf":    _try_pymupdf(path),
        "pypdf2":     _try_pypdf2(path),
    }
    best   = max(results, key=lambda k: len(results[k]))
    text   = results[best]
    if len(text.strip()) > 50:
        print(f"    → PDF read via {best} ({len(text)} chars)")
        return text
    raise ValueError(
        "Could not extract text from PDF — it may be a scanned image. "
        "Ask the candidate to send a digital PDF or .docx file."
    )


def read_docx(path: str) -> str:
    """Extract text from DOCX including tables."""
    from docx import Document
    doc   = Document(path)
    lines = [p.text for p in doc.paragraphs if p.text.strip()]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                if cell.text.strip():
                    lines.append(cell.text.strip())
    return "\n".join(lines)


def read_txt(path: str) -> str:
    with open(path, encoding="utf-8", errors="ignore") as f:
        return f.read()


def read_file(path: str) -> str:
    ext = Path(path).suffix.lower()
    if ext == ".pdf":  return read_pdf(path)
    if ext == ".docx": return read_docx(path)
    if ext == ".txt":  return read_txt(path)
    raise ValueError(f"Unsupported format: {ext} — use .pdf .docx .txt")


# ── Safe helpers ──────────────────────────────────────────────────────────────

def _s(val) -> str:
    """Any value → safe string."""
    return str(val).strip() if val is not None else ""

def _i(val) -> int:
    """Any value → safe int."""
    try: return int(val) if val is not None else 0
    except: return 0

def _l(val) -> list:
    """Any value → safe list with None items removed."""
    if not isinstance(val, list): return []
    return [item for item in val if item is not None]

def _d(val, default=None) -> dict:
    """Any value → safe dict."""
    return val if isinstance(val, dict) else (default or {})


def _sanitise(data: dict) -> dict:
    """
    Walk the parsed CV and make every field safe.
    This prevents downstream 'NoneType is not subscriptable' crashes.
    """
    if not isinstance(data, dict):
        return {}

    # Simple string fields
    for key in ["name","email","phone","city","country","linkedin",
                "github","portfolio","summary"]:
        data[key] = _s(data.get(key))

    data["years_experience"] = _i(data.get("years_experience"))

    # Simple list fields (strings inside)
    for key in ["languages_spoken","skills_technical","skills_frameworks",
                "skills_tools","skills_databases","skills_cloud","skills_soft",
                "awards","publications"]:
        data[key] = [_s(x) for x in _l(data.get(key)) if _s(x)]

    # Experience — list of dicts
    data["experience"] = [
        {
            "title":        _s(e.get("title")),
            "company":      _s(e.get("company")),
            "location":     _s(e.get("location")),
            "start":        _s(e.get("start")),
            "end":          _s(e.get("end")),
            "months":       _i(e.get("months")),
            "description":  _s(e.get("description")),
            "achievements": [_s(a) for a in _l(e.get("achievements")) if _s(a)],
            "technologies": [_s(t) for t in _l(e.get("technologies")) if _s(t)],
        }
        for e in _l(data.get("experience"))
        if isinstance(e, dict)
    ]

    # Education — list of dicts
    data["education"] = [
        {
            "degree":     _s(e.get("degree")),
            "field":      _s(e.get("field")),
            "university": _s(e.get("university")),
            "city":       _s(e.get("city")),
            "year":       _i(e.get("year")),
            "gpa":        _s(e.get("gpa")),
        }
        for e in _l(data.get("education"))
        if isinstance(e, dict)
    ]

    # Certifications — list of dicts
    data["certifications"] = [
        {
            "name":   _s(c.get("name")),
            "issuer": _s(c.get("issuer")),
            "date":   _s(c.get("date")),
        }
        for c in _l(data.get("certifications"))
        if isinstance(c, dict) and c.get("name")
    ]

    # Projects — list of dicts
    data["projects"] = [
        {
            "name":         _s(p.get("name")),
            "description":  _s(p.get("description")),
            "technologies": [_s(t) for t in _l(p.get("technologies")) if _s(t)],
            "url":          _s(p.get("url")),
            "highlights":   [_s(h) for h in _l(p.get("highlights")) if _s(h)],
        }
        for p in _l(data.get("projects"))
        if isinstance(p, dict) and p.get("name")
    ]

    return data


# ── AI Prompt ─────────────────────────────────────────────────────────────────

PARSE_PROMPT = """You are an expert HR analyst. Extract ALL information from this resume.

Return ONLY a valid JSON object. No markdown, no explanation. Use null for missing fields, [] for empty lists.

{{
  "name": "Full Name",
  "email": "email@example.com",
  "phone": "+92-300-1234567",
  "city": "Karachi",
  "country": "Pakistan",
  "linkedin": "https://linkedin.com/in/username or null",
  "github": "https://github.com/username or null",
  "portfolio": "URL or null",
  "languages_spoken": ["English", "Urdu"],
  "summary": "Professional summary or null",
  "years_experience": 4,
  "skills_technical": ["React", "JavaScript", "Python"],
  "skills_frameworks": ["Django", "Next.js"],
  "skills_tools": ["Git", "Docker", "Figma"],
  "skills_databases": ["PostgreSQL", "MongoDB"],
  "skills_cloud": ["AWS", "GCP"],
  "skills_soft": ["Leadership", "Communication"],
  "experience": [
    {{
      "title": "Senior React Developer",
      "company": "TechCorp",
      "location": "Karachi, Pakistan",
      "start": "01/2022",
      "end": "Present",
      "months": 27,
      "description": "Built consumer dashboard",
      "achievements": ["Reduced load time by 40%", "Led team of 3"],
      "technologies": ["React", "TypeScript", "Redux"]
    }}
  ],
  "education": [
    {{
      "degree": "BSc",
      "field": "Computer Science",
      "university": "FAST-NUCES",
      "city": "Karachi",
      "year": 2020,
      "gpa": "3.6"
    }}
  ],
  "certifications": [
    {{"name": "AWS Solutions Architect", "issuer": "Amazon", "date": "01/2023"}}
  ],
  "projects": [
    {{
      "name": "ShopFast",
      "description": "E-commerce platform with Stripe payments",
      "technologies": ["React", "Node.js"],
      "url": "https://github.com/user/shopfast",
      "highlights": ["300 GitHub stars", "500 daily users"]
    }}
  ],
  "awards": [],
  "publications": []
}}

IMPORTANT: Extract the GitHub URL exactly as written. Do NOT modify it.

RESUME TEXT:
{text}"""


# ── Public API ────────────────────────────────────────────────────────────────

def parse_cv(path: str) -> dict:
    """
    Parse one CV file → clean structured dict.
    Raises on failure (caller should catch and continue).
    """
    path = str(path)
    print(f"    → Reading: {Path(path).name}")

    raw_text = read_file(path)
    if len(raw_text.strip()) < 30:
        raise ValueError(f"Only {len(raw_text.strip())} chars extracted — file may be empty or image-based")

    print(f"    → Parsing with AI ({len(raw_text)} chars)...")
    result = ask_json(PARSE_PROMPT.format(text=raw_text[:8000]))

    if not isinstance(result, dict):
        raise ValueError(f"AI returned {type(result)} instead of dict")

    result = _sanitise(result)
    result["_file"] = path
    result["_name"] = Path(path).name
    return result


def parse_all(paths: list) -> list:
    """
    Parse multiple CV files.
    Returns: [{"ok": True, "data": {...}}, {"ok": False, "error": "..."}]
    Never crashes — one bad file doesn't stop the rest.
    """
    results = []
    for i, p in enumerate(paths, 1):
        print(f"\n  [{i}/{len(paths)}] {Path(p).name}")
        try:
            data = parse_cv(p)
            print(f"    ✓ {data.get('name','Unknown')} | {data.get('email','no email')} | GitHub: {data.get('github') or 'none'}")
            results.append({"ok": True, "data": data})
        except Exception as e:
            print(f"    ✗ Failed: {e}")
            results.append({"ok": False, "file": str(p), "error": str(e)})
    return results
