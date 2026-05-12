"""
profile_enricher.py
───────────────────
Enriches a candidate's profile by:
  1. Fetching real GitHub data (repos, languages, stars, activity)
  2. Checking which GitHub languages/repos match the specific job
  3. Running AI analysis combining CV + GitHub + test result + job context

This is the module that was broken before. The fix:
  - We now extract GitHub URL from the parsed CV correctly
  - We pass the job's required skills as keywords to GitHub fetcher
  - The AI prompt now includes job-specific context for relevant analysis
"""

import json
from llm import ask_json
from github_fetcher import fetch_github


# ── AI Enrichment Prompt ──────────────────────────────────────────────────────

ENRICH_PROMPT = """You are a senior talent analyst evaluating a candidate for a specific job.

Analyse their profile carefully. Use the GitHub data as REAL EVIDENCE, not just the CV claims.
For example: if CV says "React expert" but GitHub shows zero React repos → flag it.
If GitHub shows 500 stars on a React project → that's real social proof.

JOB REQUIREMENTS (what we need):
{job_requirements}

CANDIDATE CV DATA:
{cv}

GITHUB PROFILE DATA (fetched live from GitHub API):
{github}

TEST RESULT:
{test}

Based on ALL of this, return ONLY valid JSON — no markdown, no explanation:
{{
  "bio": "2-3 sentence professional summary referencing real evidence",
  "level": "Junior",
  "tech_depth": "Intermediate",
  "leadership": "Low",
  "trajectory": "Rising Star",

  "github_analysis": {{
    "has_github": true,
    "profile_active": true,
    "top_languages": ["JavaScript", "React"],
    "relevant_to_job": true,
    "relevant_repos": ["shopfast - React e-commerce with 300 stars"],
    "language_match": ["React", "TypeScript"],
    "red_flags": ["Claims TypeScript on CV but no TypeScript repos on GitHub"],
    "signal_strength": "Strong",
    "summary": "Active GitHub with 12 repos. React is top language matching the job. 300 total stars shows real community value."
  }},

  "strengths": [
    "GitHub confirms React expertise: 8 React repos, 300 stars",
    "4 years shipping consumer apps with measurable impact",
    "Led team of 3 — shows early leadership"
  ],

  "job_fit_notes": "Strong technical match. GitHub directly confirms CV claims. Missing TypeScript experience could be a gap.",

  "interview_topics": [
    "Walk through ShopFast architecture",
    "React performance optimisation",
    "Experience with TypeScript at scale"
  ],

  "concerns": [
    "No TypeScript on GitHub despite listing it on CV",
    "Short tenure at second company (8 months)"
  ],

  "location_fit": "Karachi — matches job location",
  "language_fit": "Professional English confirmed",

  "verdict": "Strong candidate. GitHub actively confirms React and JavaScript claims with real projects and stars. TypeScript gap needs verification in interview."
}}

level: Junior / Mid / Senior / Staff / Principal
tech_depth: Expert / Advanced / Intermediate / Beginner
leadership: High / Medium / Low
trajectory: Rising Star / Steady / Senior Expert / Career Pivoting
signal_strength: Strong / Moderate / Weak / No GitHub"""


def enrich_candidate(candidate: dict, test_result: dict, job_desc: str, job_skills: list = None) -> dict:
    """
    Full enrichment for one candidate.

    Steps:
      1. Extract GitHub URL from the parsed CV
      2. Fetch GitHub data with job skills as keywords (for relevance scoring)
      3. Run AI enrichment with all context

    Parameters:
      candidate   — match result from job_matcher (has full_cv inside)
      test_result — {"score": 85, "answers": {...}} or {}
      job_desc    — full job description text
      job_skills  — list of skills/keywords from the job (for GitHub matching)

    Returns:
      {
        "github":   {...real GitHub data...},
        "linkedin": {...},
        "enriched": {...AI analysis...}
      }
    """
    cv           = candidate.get("full_cv") or {}
    github_url   = cv.get("github", "").strip()
    linkedin_url = cv.get("linkedin", "").strip()
    name         = candidate.get("candidate_name", "Unknown")

    if job_skills is None:
        job_skills = []

    # ── Step 1: GitHub ────────────────────────────────────────────────────
    github_data = {}

    if github_url:
        print(f"    → GitHub: {github_url}")
        github_data = fetch_github(github_url, job_keywords=job_skills)

        if github_data.get("error"):
            print(f"      ⚠  {github_data['error']}")
        else:
            repos    = github_data.get("public_repos", 0)
            stars    = github_data.get("total_stars", 0)
            langs    = ", ".join(github_data.get("top_languages", [])[:5]) or "none"
            matched  = ", ".join(github_data.get("language_match", [])) or "none"
            score    = github_data.get("github_score", 0)
            print(f"      ✓ {repos} repos | {stars} stars | Languages: {langs}")
            print(f"      ✓ Job language match: {matched} | GitHub score: {score}/100")
            if github_data.get("relevant_repos"):
                print(f"      ✓ Relevant repos: {len(github_data['relevant_repos'])} found")
    else:
        print(f"    → No GitHub URL in CV for {name}")

    # ── Step 2: LinkedIn (URL only — scraping blocked) ────────────────────
    linkedin_data = {}
    if linkedin_url:
        username = linkedin_url.rstrip("/").split("/")[-1]
        linkedin_data = {
            "url":      linkedin_url,
            "username": username,
            "note":     "LinkedIn requires manual review — automated access is blocked",
        }
        print(f"    → LinkedIn: {linkedin_url}")

    # ── Step 3: AI Enrichment ─────────────────────────────────────────────
    print(f"    → Running AI enrichment...")

    # Build job requirements summary for the AI
    job_requirements = f"""
Required Skills: {', '.join(job_skills) if job_skills else 'See full job description'}
Job Description Summary: {job_desc[:500]}
""".strip()

    # Clean CV — remove internal metadata keys
    cv_for_ai = {k: v for k, v in cv.items() if not k.startswith("_")}

    # Build GitHub summary for AI — include relevance data
    if github_data and not github_data.get("error"):
        github_for_ai = {
            "username":         github_data.get("username"),
            "public_repos":     github_data.get("public_repos"),
            "followers":        github_data.get("followers"),
            "account_since":    github_data.get("account_since"),
            "total_stars":      github_data.get("total_stars"),
            "top_languages":    github_data.get("top_languages"),
            "language_match_with_job": github_data.get("language_match"),
            "relevant_repos":   github_data.get("relevant_repos"),
            "recent_repos":     github_data.get("recent_repos"),
            "activity_signal":  github_data.get("activity_signal"),
            "github_score":     github_data.get("github_score"),
        }
    else:
        github_for_ai = github_data or {"status": "No GitHub URL provided in CV"}

    try:
        enriched = ask_json(ENRICH_PROMPT.format(
            job_requirements = job_requirements,
            cv               = json.dumps(cv_for_ai, indent=2)[:3000],
            github           = json.dumps(github_for_ai, indent=2),
            test             = json.dumps(test_result) if test_result else "Not submitted yet",
        ))
    except Exception as e:
        print(f"    ⚠  AI enrichment failed: {e}")
        enriched = {
            "bio":            f"CV parsed for {name}. Manual review needed.",
            "level":          "Unknown",
            "tech_depth":     "Unknown",
            "leadership":     "Unknown",
            "trajectory":     "Unknown",
            "github_analysis": github_for_ai,
            "strengths":      [],
            "concerns":       [],
            "interview_topics": [],
            "verdict":        "Manual review required — AI enrichment failed",
        }

    return {
        "github":   github_data,
        "linkedin": linkedin_data,
        "enriched": enriched,
    }
