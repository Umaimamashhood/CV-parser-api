"""
config.py
─────────
Single source of truth for all settings.
Reads from .env file. Every other module imports from here.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

BASE_DIR = Path(__file__).parent
load_dotenv(BASE_DIR / ".env")

# AI (Groq — free at console.groq.com)
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")

# Email (Gmail App Password)
SMTP_HOST     = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.getenv("SMTP_PORT", 587))
SMTP_USER     = os.getenv("SMTP_USER", "")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
COMPANY_NAME  = os.getenv("COMPANY_NAME", "Our Company")

# Pipeline
SHORTLIST_THRESHOLD = int(os.getenv("SHORTLIST_THRESHOLD", 60))

# Database (SQLite by default, swap for PostgreSQL/MySQL in .env)
DATABASE_URL = os.getenv("DATABASE_URL", f"sqlite:///{BASE_DIR}/hiring.db")

# Folders (auto-created)
UPLOADS_DIR = BASE_DIR / "uploads"
CV_DIR      = UPLOADS_DIR / "cvs"
JOBS_DIR    = UPLOADS_DIR / "jobs"
RESULTS_DIR = BASE_DIR / "results"

for d in [CV_DIR, JOBS_DIR, RESULTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


def validate() -> bool:
    """Check required config is set. Call at startup."""
    if not GROQ_API_KEY or GROQ_API_KEY == "your_groq_api_key_here":
        print("  ✗ GROQ_API_KEY missing in .env → get free key at console.groq.com")
        return False
    return True
