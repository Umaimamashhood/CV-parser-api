"""
scoring_engine.py
─────────────────
Computes final weighted score for each shortlisted candidate.

Score breakdown:
  40% — Job Match (CV vs job description)
  30% — Technical Test (submitted answers)
  20% — Profile Quality (GitHub activity, projects, career trajectory)
  10% — Location + Language fit

Also fetches GitHub data and runs AI enrichment per candidate.
"""

import json
from llm import ask_json
from profile_enricher import enrich_candidate


SCORE_PROMPT = """You are the final hiring decision-maker. Compute a weighted final score.

SCORING WEIGHTS:
  job_match     = 40%  (CV vs job requirements)
  test          = 30%  (technical assessment)
  profile       = 20%  (GitHub activity, projects, career quality)
  location_lang = 10%  (location fit + communication)

INPUTS:
  Job match score: {jm}/100
  Test score: {ts}  (if null: use job_match skills score × 0.85 as proxy)
  GitHub score: {github_score}/100
  Enriched profile:
{profile}

Return ONLY valid JSON — no markdown:
{{
  "final": 82,
  "breakdown": {{
    "job_match":     {{"weight": 0.40, "raw": 85, "contribution": 34.0}},
    "test":          {{"weight": 0.30, "raw": 78, "contribution": 23.4}},
    "profile":       {{"weight": 0.20, "raw": 88, "contribution": 17.6}},
    "location_lang": {{"weight": 0.10, "raw": 95, "contribution": 9.5}}
  }},
  "tier": "B",
  "decision": "Hire",
  "interview_type": "Technical deep-dive + culture fit",
  "pitch": "4-year React dev, shipped 50k DAU app, GitHub confirms expertise with 300 stars",
  "next_steps": ["Schedule technical interview", "Review ShopFast repo live", "Check references"]
}}

tier: A=85-100, B=70-84, C=55-69, D<55
decision: exactly "Strong Hire" / "Hire" / "Maybe" / "No Hire"
pitch: must reference REAL details (specific numbers, project names, GitHub facts)
For profile score: use GitHub score heavily — if GitHub is Strong, profile score is 80+."""


def score_one(candidate: dict, enrichment: dict, test_score) -> dict:
    """Compute final score for one candidate."""
    enriched     = enrichment.get("enriched") or {}
    github_data  = enrichment.get("github") or {}
    github_score = github_data.get("github_score", 0) if not github_data.get("error") else 0

    profile_summary = {
        "bio":             enriched.get("bio", ""),
        "level":           enriched.get("level", ""),
        "tech_depth":      enriched.get("tech_depth", ""),
        "leadership":      enriched.get("leadership", ""),
        "trajectory":      enriched.get("trajectory", ""),
        "strengths":       enriched.get("strengths", []),
        "concerns":        enriched.get("concerns", []),
        "github_analysis": enriched.get("github_analysis", {}),
        "verdict":         enriched.get("verdict", ""),
        "location_fit":    enriched.get("location_fit", ""),
        "language_fit":    enriched.get("language_fit", ""),
        "job_fit_notes":   enriched.get("job_fit_notes", ""),
    }

    try:
        result = ask_json(SCORE_PROMPT.format(
            jm           = candidate.get("score", 0),
            ts           = test_score if test_score is not None else "null (not submitted)",
            github_score = github_score,
            profile      = json.dumps(profile_summary, indent=2),
        ))
    except Exception as e:
        print(f"    ⚠  Scoring AI failed: {e}")
        result = {}

    if not isinstance(result, dict):
        result = {}

    # Safe defaults
    result["final"]         = int(result.get("final") or 0)
    result["tier"]          = str(result.get("tier") or "D")
    result["decision"]      = str(result.get("decision") or "No Hire")
    result["pitch"]         = str(result.get("pitch") or "")
    result["interview_type"]= str(result.get("interview_type") or "")
    result["next_steps"]    = result.get("next_steps") or []
    result["breakdown"]     = result.get("breakdown") or {}

    return result


def score_and_rank(shortlisted: list, test_results: dict, job_desc: str, job_skills: list = None) -> list:
    """
    Enrich + score all shortlisted candidates. Returns ranked list.

    Parameters:
      shortlisted  — from job_matcher.split_shortlist()
      test_results — {email: {"score": 85, "answers": {...}}}
      job_desc     — full job description
      job_skills   — list of required skills (for GitHub matching)
    """
    if job_skills is None:
        job_skills = []

    print(f"\n  Scoring {len(shortlisted)} shortlisted candidate(s)...")
    ranked = []

    for i, candidate in enumerate(shortlisted, 1):
        name  = candidate.get("candidate_name", "Unknown")
        email = candidate.get("candidate_email", "")
        print(f"\n  [{i}/{len(shortlisted)}] {name}")

        try:
            # Get test score
            test_data  = (test_results or {}).get(email, {})
            test_score = test_data.get("score") if test_data else None
            print(f"    → Test: {test_score}/100" if test_score is not None else "    → No test result yet")

            # Enrich (GitHub + AI)
            enrichment = enrich_candidate(candidate, test_data, job_desc, job_skills)

            # Final score
            scoring = score_one(candidate, enrichment, test_score)

            cv = candidate.get("full_cv") or {}
            ranked.append({
                "rank":    0,   # set after sort
                "name":    name,
                "email":   email,
                "phone":   candidate.get("candidate_phone", ""),
                "contact": {
                    "email":    email,
                    "phone":    cv.get("phone", ""),
                    "linkedin": cv.get("linkedin", ""),
                    "github":   cv.get("github", ""),
                    "city":     cv.get("city", ""),
                    "country":  cv.get("country", ""),
                },
                "job_match": {
                    "score":      candidate.get("score"),
                    "label":      candidate.get("recommendation"),
                    "matched":    candidate.get("skills", {}).get("matched", []),
                    "missing":    candidate.get("skills", {}).get("missing", []),
                    "bonus":      candidate.get("skills", {}).get("bonus", []),
                    "strengths":  candidate.get("strengths", []),
                    "red_flags":  candidate.get("red_flags", []),
                    "test_focus": candidate.get("test_focus", []),
                },
                "test": {
                    "score":   test_score,
                    "sent":    candidate.get("test_sent", False),
                    "sent_at": candidate.get("test_sent_at", ""),
                    "title":   (candidate.get("matched_test") or {}).get("title", ""),
                    "answers": test_data.get("answers", {}),
                },
                "github":    enrichment.get("github", {}),
                "linkedin":  enrichment.get("linkedin", {}),
                "enriched":  enrichment.get("enriched", {}),
                "scoring":   scoring,
                "final":     scoring.get("final", 0),
                "tier":      scoring.get("tier", "D"),
                "decision":  scoring.get("decision", "No Hire"),
                "pitch":     scoring.get("pitch", ""),
                "interview_type": scoring.get("interview_type", ""),
                "next_steps":     scoring.get("next_steps", []),
            })

            print(f"    ✓ Final: {scoring.get('final',0)}/100 | Tier {scoring.get('tier','?')} | {scoring.get('decision','')}")

        except Exception as e:
            print(f"    ✗ Scoring failed for {name}: {e}")

    ranked.sort(key=lambda x: x.get("final", 0), reverse=True)
    for i, r in enumerate(ranked, 1):
        r["rank"] = i

    return ranked
