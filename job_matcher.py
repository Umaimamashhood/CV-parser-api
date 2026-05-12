"""
job_matcher.py
──────────────
Scores each CV against a job description using Groq AI.

Supports bulk mode: match MANY CVs against MANY jobs.
For each CV+job pair, returns a score (0-100) and shortlist decision.

Bug fixes applied:
  - _safe_*() helpers prevent None crashes anywhere in the result
  - AI call wrapped in try/except — one failure doesn't stop the pipeline
  - All list fields sanitised after AI response
"""

import json
from llm import ask_json
from config import SHORTLIST_THRESHOLD
from database import find_best_test


# ── Safe helpers ──────────────────────────────────────────────────────────────

def _s(v) -> str:   return str(v).strip() if v is not None else ""
def _i(v) -> int:
    try: return int(v) if v is not None else 0
    except: return 0
def _l(v) -> list:
    if not isinstance(v, list): return []
    return [x for x in v if x is not None]
def _d(v) -> dict:  return v if isinstance(v, dict) else {}


# ── Match Prompt ──────────────────────────────────────────────────────────────

MATCH_PROMPT = """You are a strict technical recruiter. Score this candidate against the job.

JOB DESCRIPTION:
{job}

CANDIDATE (parsed from CV):
{candidate}

Be honest. Don't inflate scores. Score 80+ only if clearly qualified.

Return ONLY valid JSON. No markdown, no explanation. ALL fields required.

{{
  "score": 75,
  "recommendation": "Good Match",
  "shortlist": true,
  "shortlist_reason": "4 years React, strong portfolio, Karachi-based",
  "skills": {{
    "score": 85,
    "matched": ["React", "TypeScript", "Tailwind"],
    "missing": ["GraphQL"],
    "bonus": ["Next.js", "Open source work"]
  }},
  "experience": {{
    "score": 78,
    "years_needed": 3,
    "years_have": 4,
    "relevance": "High",
    "notes": "Consumer apps at scale, relevant domain"
  }},
  "education": {{"score": 80, "ok": true, "notes": "BSc CS"}},
  "location":  {{"score": 95, "notes": "Karachi — matches job location"}},
  "language":  {{"score": 100,"notes": "Fluent English and Urdu"}},
  "strengths":  ["Led team of 3", "50k DAU app", "Active GitHub"],
  "red_flags":  [],
  "test_focus": ["React hooks", "State management", "Performance"]
}}

score: 0-100 integer
shortlist: true ONLY if score >= {threshold}
recommendation: exactly "Strong Match"(85+) / "Good Match"(70-84) / "Partial Match"(55-69) / "Weak Match"(<55)
All list fields must be lists, never null."""


# ── Core matching function ────────────────────────────────────────────────────

def match_one(cv: dict, job_desc: str, job_title: str) -> dict:
    """
    Score one CV against one job.
    Always returns a safe dict — never crashes.
    """
    if not isinstance(cv, dict):
        cv = {}

    # Build a focused profile to send to AI (just the relevant fields)
    profile = {
        "name":              _s(cv.get("name")) or "Unknown",
        "city":              _s(cv.get("city")),
        "country":           _s(cv.get("country")),
        "years_experience":  _i(cv.get("years_experience")),
        "languages_spoken":  _l(cv.get("languages_spoken")),
        "skills_technical":  _l(cv.get("skills_technical")),
        "skills_frameworks": _l(cv.get("skills_frameworks")),
        "skills_tools":      _l(cv.get("skills_tools")),
        "experience": [
            {
                "title":        _s(e.get("title")),
                "company":      _s(e.get("company")),
                "months":       _i(e.get("months")),
                "achievements": _l(e.get("achievements"))[:3],
                "technologies": _l(e.get("technologies")),
            }
            for e in _l(cv.get("experience"))[:5]
            if isinstance(e, dict)
        ],
        "education":      _l(cv.get("education")),
        "certifications": [_s(c.get("name")) for c in _l(cv.get("certifications")) if isinstance(c, dict)],
        "projects": [
            {
                "name":         _s(p.get("name")),
                "technologies": _l(p.get("technologies")),
                "highlights":   _l(p.get("highlights")),
                "url":          _s(p.get("url")),
            }
            for p in _l(cv.get("projects"))[:4]
            if isinstance(p, dict)
        ],
    }

    # Call AI — catch any failure
    try:
        result = ask_json(MATCH_PROMPT.format(
            job       = job_desc[:3000],
            candidate = json.dumps(profile, indent=2),
            threshold = SHORTLIST_THRESHOLD,
        ))
    except Exception as e:
        print(f"    ⚠  AI match failed ({e}) — scoring 0")
        result = {}

    # Guarantee dict
    if not isinstance(result, dict):
        result = {}

    # ── Sanitise every field ──────────────────────────────────────────────
    result["score"]            = _i(result.get("score"))
    result["recommendation"]   = _s(result.get("recommendation")) or "Weak Match"
    result["shortlist_reason"] = _s(result.get("shortlist_reason"))

    # Shortlist decision
    ai_sl = result.get("shortlist")
    result["shortlist"] = bool(ai_sl) if isinstance(ai_sl, bool) else result["score"] >= SHORTLIST_THRESHOLD

    # Skills block
    sk = _d(result.get("skills"))
    result["skills"] = {
        "score":   _i(sk.get("score")),
        "matched": _l(sk.get("matched")),
        "missing": _l(sk.get("missing")),
        "bonus":   _l(sk.get("bonus")),
    }

    # Experience block
    ex = _d(result.get("experience"))
    result["experience"] = {
        "score":        _i(ex.get("score")),
        "years_needed": _i(ex.get("years_needed")),
        "years_have":   _i(ex.get("years_have")),
        "relevance":    _s(ex.get("relevance")),
        "notes":        _s(ex.get("notes")),
    }

    # Simple blocks
    ed = _d(result.get("education"))
    result["education"] = {"score": _i(ed.get("score")), "ok": bool(ed.get("ok")), "notes": _s(ed.get("notes"))}

    lo = _d(result.get("location"))
    result["location"] = {"score": _i(lo.get("score")), "notes": _s(lo.get("notes"))}

    la = _d(result.get("language"))
    result["language"] = {"score": _i(la.get("score")), "notes": _s(la.get("notes"))}

    # List fields
    result["strengths"]  = [_s(x) for x in _l(result.get("strengths"))  if _s(x)]
    result["red_flags"]  = [_s(x) for x in _l(result.get("red_flags"))  if _s(x)]
    result["test_focus"] = [_s(x) for x in _l(result.get("test_focus")) if _s(x)]

    # Attach identity
    result["candidate_name"]  = _s(cv.get("name")) or "Unknown"
    result["candidate_email"] = _s(cv.get("email"))
    result["candidate_phone"] = _s(cv.get("phone"))
    result["source_file"]     = _s(cv.get("_file"))
    result["full_cv"]         = cv
    result["github_url"]      = _s(cv.get("github"))   # store for enrichment

    # Find the right test for this job
    try:
        result["matched_test"] = find_best_test(job_desc, job_title)
    except Exception:
        result["matched_test"] = None

    return result


# ── Match all CVs against one job ─────────────────────────────────────────────

def match_all(parsed_cvs: list, job_desc: str, job_title: str) -> list:
    """
    Match every successfully parsed CV against one job.
    Returns results sorted by score (highest first).
    """
    candidates = [r["data"] for r in (parsed_cvs or []) if isinstance(r, dict) and r.get("ok")]
    print(f"\n  Matching {len(candidates)} CV(s) to: {job_title}")

    results = []
    for i, cv in enumerate(candidates, 1):
        name = _s(cv.get("name")) or "Unknown"
        print(f"  [{i}/{len(candidates)}] {name}")
        try:
            match = match_one(cv, job_desc, job_title)
            sc = match.get("score", 0)
            sl = "✓ SHORTLISTED" if match.get("shortlist") else "✗ rejected"
            print(f"    → {sc}/100  |  {match.get('recommendation','')}  |  {sl}")
            results.append(match)
        except Exception as e:
            print(f"    ✗ Skipped {name}: {e}")

    results.sort(key=lambda x: x.get("score", 0), reverse=True)
    return results


# ── Bulk: match all CVs against all jobs ──────────────────────────────────────

def match_bulk(parsed_cvs: list, jobs: list) -> dict:
    """
    Match ALL CVs against ALL jobs.

    Parameters:
      parsed_cvs — output from cv_parser.parse_all()
      jobs       — list of {"id", "title", "description"} dicts

    Returns:
      {
        "job_id_1": [match_result, match_result, ...],
        "job_id_2": [match_result, match_result, ...],
      }
    """
    results = {}
    for job in jobs:
        job_id    = job.get("id", "unknown")
        job_title = job.get("title", "")
        job_desc  = job.get("description", "")
        print(f"\n{'═'*54}")
        print(f"  JOB: {job_title} (id={job_id})")
        print(f"{'═'*54}")
        results[job_id] = match_all(parsed_cvs, job_desc, job_title)
    return results


# ── Split shortlisted / rejected ──────────────────────────────────────────────

def split_shortlist(results: list) -> tuple:
    """Split match results into (shortlisted, rejected) lists."""
    sl  = [r for r in results if r.get("shortlist")]
    rej = [r for r in results if not r.get("shortlist")]
    return sl, rej
