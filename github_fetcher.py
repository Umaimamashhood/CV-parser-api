"""
github_fetcher.py
─────────────────
Fetches real GitHub profile data using the public GitHub API.
No API key needed. Free tier: 60 requests/hour.

What we fetch per candidate:
  - Account age, public repos, followers, bio
  - Every non-fork repo: name, language, stars, description, last updated
  - Aggregate: top languages used, total stars earned

What we check against the job:
  - Do their GitHub languages match the job's required tech?
  - Do they have repos relevant to the role?
  - How active are they? (recent commits)
  - Any stars? (proof other developers valued their work)

Usage:
  from github_fetcher import fetch_github
  data = fetch_github("https://github.com/username")
  # data["top_languages"], data["total_stars"], data["relevant_repos"], etc.
"""

import json
import re
import urllib.request
import urllib.error
from datetime import datetime


def _extract_username(github_url: str) -> str:
    """
    Extract GitHub username from various URL formats.
    Works with:
      https://github.com/username
      github.com/username
      username  (plain username, no URL)
    """
    if not github_url:
        return ""

    url = github_url.strip().rstrip("/")

    # If it contains github.com, split on / and take the last meaningful part
    if "github.com" in url:
        parts = url.split("github.com/")
        if len(parts) > 1:
            # Take first path segment (username, not a repo path)
            username = parts[1].split("/")[0].strip()
            return username

    # If no github.com in URL, treat the whole thing as a username
    # Strip @ if someone wrote @username
    username = url.lstrip("@").split("/")[0].strip()
    return username


def _get(url: str) -> dict | list:
    """Make a GET request to GitHub API and return parsed JSON."""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "HiringPipeline/1.0",
            "Accept":     "application/vnd.github.v3+json",
        }
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read())


def fetch_github(github_url: str, job_keywords: list = None) -> dict:
    """
    Fetch and analyse a GitHub profile.

    Parameters:
      github_url   — GitHub URL or username from the candidate's CV
      job_keywords — list of tech keywords from the job description
                     (e.g. ["React", "TypeScript", "Node.js"])
                     Used to find repos relevant to the role.

    Returns a dict with:
      username, profile_url, public_repos, followers, account_since,
      top_languages, total_stars, recent_repos, relevant_repos,
      language_match (which job keywords appear in their GitHub),
      activity_signal, github_score (0-100)

    Returns {"error": "..."} if anything fails.
    """
    if job_keywords is None:
        job_keywords = []

    username = _extract_username(github_url)
    if not username:
        return {"error": "Could not extract GitHub username from URL"}

    try:
        # ── Fetch user profile ────────────────────────────────────────────
        user = _get(f"https://api.github.com/users/{username}")

        # ── Fetch repositories ────────────────────────────────────────────
        repos_raw = _get(
            f"https://api.github.com/users/{username}/repos"
            f"?per_page=100&sort=updated&type=owner"
        )

        # ── Process repos ─────────────────────────────────────────────────
        languages   = {}   # language → repo count
        total_stars = 0
        all_repos   = []

        for repo in repos_raw:
            if repo.get("fork"):
                continue   # skip forks — we want original work only

            lang  = repo.get("language") or ""
            stars = repo.get("stargazers_count", 0)

            if lang:
                languages[lang] = languages.get(lang, 0) + 1

            total_stars += stars

            all_repos.append({
                "name":        repo.get("name", ""),
                "description": (repo.get("description") or "").strip(),
                "language":    lang,
                "stars":       stars,
                "updated":     repo.get("updated_at", "")[:10],
                "url":         repo.get("html_url", ""),
                "topics":      repo.get("topics", []),
            })

        # Sort languages by usage count (most-used first)
        top_languages = sorted(languages, key=languages.get, reverse=True)[:8]

        # Sort repos by last updated (most recent first)
        all_repos.sort(key=lambda r: r["updated"], reverse=True)
        recent_repos = all_repos[:6]

        # ── Job relevance check ───────────────────────────────────────────
        # Which job keywords appear in their repos (languages, topics, names)?
        job_kw_lower = [kw.lower() for kw in job_keywords]
        lang_lower   = [l.lower() for l in top_languages]

        language_match = [
            kw for kw in job_keywords
            if kw.lower() in lang_lower
        ]

        # Find repos that mention job keywords in name/description/language/topics
        relevant_repos = []
        for repo in all_repos:
            repo_text = " ".join([
                repo["name"], repo["description"], repo["language"],
                " ".join(repo.get("topics", []))
            ]).lower()
            if any(kw in repo_text for kw in job_kw_lower):
                relevant_repos.append(repo)

        # ── Activity signal ───────────────────────────────────────────────
        # Check if they committed anything in the last 6 months
        active = False
        if recent_repos:
            last_update = recent_repos[0].get("updated", "")
            if last_update:
                try:
                    months_ago = (datetime.utcnow() - datetime.fromisoformat(last_update)).days / 30
                    active = months_ago <= 6
                except Exception:
                    pass

        activity_signal = "Active (committed in last 6 months)" if active else "Inactive (no recent commits)"

        # ── GitHub score (0-100) ──────────────────────────────────────────
        # Simple heuristic score based on what we found
        score = 0
        score += min(len(all_repos) * 3, 30)         # up to 30 pts for repo count
        score += min(total_stars * 2, 25)             # up to 25 pts for stars
        score += min(len(language_match) * 10, 25)    # up to 25 pts for matching langs
        score += 10 if active else 0                  # 10 pts for recent activity
        score += min(len(relevant_repos) * 5, 10)     # up to 10 pts for relevant repos
        score = min(score, 100)

        return {
            "username":       username,
            "profile_url":    f"https://github.com/{username}",
            "public_repos":   user.get("public_repos", 0),
            "followers":      user.get("followers", 0),
            "following":      user.get("following", 0),
            "account_since":  (user.get("created_at") or "")[:4],
            "bio":            (user.get("bio") or "").strip(),
            "top_languages":  top_languages,
            "total_stars":    total_stars,
            "recent_repos":   recent_repos,
            "relevant_repos": relevant_repos[:4],     # repos matching the job
            "language_match": language_match,         # job keywords in their GitHub
            "activity_signal":activity_signal,
            "github_score":   score,
        }

    except urllib.error.HTTPError as e:
        if e.code == 404:
            return {"error": f"GitHub user '{username}' not found — check the URL in CV"}
        if e.code == 403:
            return {"error": "GitHub API rate limit hit (60/hour) — wait an hour and retry"}
        return {"error": f"GitHub API error: HTTP {e.code}"}

    except urllib.error.URLError as e:
        return {"error": f"Network error: {str(e.reason)[:80]}"}

    except Exception as e:
        return {"error": f"Unexpected error fetching GitHub: {str(e)[:120]}"}
