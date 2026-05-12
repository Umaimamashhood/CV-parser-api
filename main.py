"""
main.py
───────
Runs the full hiring pipeline. Supports bulk mode (many CVs × many jobs).

Single job:
  python main.py --job uploads/jobs/react.txt --cvs uploads/cvs/ 

Multiple jobs (all CVs checked against each job):
  python main.py --jobs uploads/jobs/ --cvs uploads/cvs/ 

With test results:
  python main.py --job uploads/jobs/react.txt --cvs uploads/cvs/ --test-results scores.json

Seed test bank:
  python main.py --seed
"""

import argparse
import json
import sys
from pathlib import Path
from datetime import datetime

import config
from config import RESULTS_DIR
from database import seed, all_tests, save_run, get_job, list_jobs
from cv_parser import parse_all
from job_matcher import match_all, split_shortlist
from email_sender import send_all_tests
from scoring_engine import score_and_rank
from report_generator import generate

SUPPORTED = {".pdf", ".docx", ".txt"}


# ── File collection ───────────────────────────────────────────────────────────

def collect_cvs(sources: list) -> list:
    """Collect CV file paths from files and/or folders."""
    files = []
    for s in sources:
        p = Path(s)
        if p.is_dir():
            for ext in SUPPORTED:
                files.extend(p.glob(f"*{ext}"))
                files.extend(p.glob(f"*{ext.upper()}"))
        elif p.is_file() and p.suffix.lower() in SUPPORTED:
            files.append(p)
        else:
            print(f"  ⚠  Skipping: {s}")
    return sorted(list({str(f) for f in files}))


def collect_jobs(sources: list) -> list:
    """Collect job description .txt files from files and/or folders."""
    files = []
    for s in sources:
        p = Path(s)
        if p.is_dir():
            files.extend(p.glob("*.txt"))
        elif p.is_file() and p.suffix.lower() == ".txt":
            files.append(p)
    return sorted(list({str(f) for f in files}))


def load_job_file(path: str) -> dict:
    """Load a job description from a .txt file."""
    content   = Path(path).read_text(encoding="utf-8", errors="ignore")
    lines     = [l.strip() for l in content.splitlines() if l.strip()]
    title     = lines[0].lstrip("#").strip() if lines else Path(path).stem
    return {"id": Path(path).stem, "title": title, "description": content, "file": path}


# ── Pipeline for one job ──────────────────────────────────────────────────────

def run_one_job(job: dict, parsed_cvs: list, test_results: dict, no_email: bool) -> dict:
    """
    Run the full pipeline for one job against all CVs.
    Returns a results dict.
    """
    job_desc   = job["description"]
    job_title  = job["title"]
    job_id     = job["id"]

    # Extract required skills from the job for GitHub matching
    # We take all skills from shortlisted candidates later,
    # but we can also do a quick keyword extraction here
    from database import find_best_test
    test = find_best_test(job_desc, job_title)
    job_skills = test.get("keywords", []) if test else []

    print(f"\n  JOB: {job_title}")

    # Step 2: Match
    matches = match_all(parsed_cvs, job_desc, job_title)

    # Step 3: Shortlist
    shortlisted, rejected = split_shortlist(matches)
    print(f"\n  ✓ Shortlisted: {len(shortlisted)}  ✗ Rejected: {len(rejected)}")
    for c in shortlisted:
        test_name = (c.get("matched_test") or {}).get("title", "no test")
        print(f"    · {c.get('candidate_name')} — {c.get('score')}/100 → {test_name}")

    if not shortlisted:
        print(f"  No candidates passed threshold ({config.SHORTLIST_THRESHOLD})")
        return {
            "job_id": job_id, "job_title": job_title,
            "shortlisted": 0, "ranked": [],
            "rejected": [{"name": c.get("candidate_name"), "score": c.get("score")} for c in rejected],
        }

    # Step 4: Send tests
    print(f"\n  STEP 4: Sending tests...")
    if no_email:
        print("  (--no-email — skipping)")
        for c in shortlisted:
            c["test_sent"] = False
    else:
        shortlisted = send_all_tests(shortlisted, job_title)

    # Step 5: Score and rank (includes GitHub enrichment)
    print(f"\n  STEP 5: Scoring and ranking...")
    ranked = score_and_rank(shortlisted, test_results, job_desc, job_skills)

    # Generate report
    ts        = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe_title = "".join(c for c in job_title if c.isalnum() or c in " _-")[:30].strip()
    html_path  = str(RESULTS_DIR / f"report_{safe_title}_{ts}.html")
    generate(ranked, job_title, config.COMPANY_NAME, html_path)

    result = {
        "job_id":     job_id,
        "job_title":  job_title,
        "cv_count":   len([r for r in parsed_cvs if r.get("ok")]),
        "shortlisted":len(shortlisted),
        "ranked":     ranked,
        "rejected":   [{"name": c.get("candidate_name"), "score": c.get("score")} for c in rejected],
        "html_report":html_path,
    }

    save_run(ts + "_" + job_id[:8], result)
    print(f"\n  📄 Report saved: {html_path}")
    return result


# ── Main entry point ──────────────────────────────────────────────────────────

def run(job_files: list, cv_sources: list, test_results_file: str = None, no_email: bool = False):
    print("""
╔═══════════════════════════════════════════════════════╗
║        AI HIRING PIPELINE                             ║
╚═══════════════════════════════════════════════════════╝""")

    if not config.validate():
        sys.exit(1)

    # Load jobs
    jobs = [load_job_file(f) for f in job_files]
    if not jobs:
        print("  ✗ No job files found.")
        sys.exit(1)

    # Collect CV files
    cv_files = collect_cvs(cv_sources)
    if not cv_files:
        print("  ✗ No CV files found (.pdf .docx .txt)")
        sys.exit(1)

    print(f"\n  Jobs: {len(jobs)}")
    for j in jobs:
        print(f"    · {j['title']}")
    print(f"\n  CVs: {len(cv_files)}")
    for f in cv_files:
        print(f"    · {Path(f).name}")

    # Load test results
    test_results = {}
    if test_results_file and Path(test_results_file).exists():
        test_results = json.loads(Path(test_results_file).read_text())
        print(f"\n  Test results: {len(test_results)} loaded")

    # Seed if empty
    if not all_tests():
        print("\n  Seeding test bank...")
        seed()

    # STEP 1: Parse all CVs ONCE (used for all jobs)
    print(f"\n{'─'*54}")
    print(f"  STEP 1 / {len(jobs)+4}  ·  PARSING {len(cv_files)} CVs")
    print(f"{'─'*54}")
    parsed_cvs = parse_all(cv_files)
    ok = sum(1 for r in parsed_cvs if r.get("ok"))
    print(f"\n  Parsed: {ok}/{len(cv_files)} CVs")

    if ok == 0:
        print("  ✗ No CVs parsed successfully. Check files and try again.")
        sys.exit(1)

    # Run pipeline for each job
    all_results = []
    for i, job in enumerate(jobs, 1):
        print(f"\n{'═'*54}")
        print(f"  JOB {i}/{len(jobs)}: {job['title']}")
        print(f"{'═'*54}")
        result = run_one_job(job, parsed_cvs, test_results, no_email)
        all_results.append(result)

    # Final summary
    print(f"\n{'═'*54}")
    print("  PIPELINE COMPLETE")
    print(f"{'═'*54}")
    for r in all_results:
        print(f"\n  Job: {r['job_title']}")
        print(f"    CVs processed:  {r.get('cv_count',0)}")
        print(f"    Shortlisted:    {r.get('shortlisted',0)}")
        print(f"    Final ranked:   {len(r.get('ranked',[]))}")
        if r.get("ranked"):
            print(f"    Top candidates:")
            for c in r["ranked"][:3]:
                print(f"      #{c['rank']}  {c['name']:<28}  {c['final']}/100  Tier {c['tier']}  {c['decision']}")
        if r.get("html_report"):
            print(f"    Report: {r['html_report']}")

    return all_results


def main():
    p = argparse.ArgumentParser(description="AI Hiring Pipeline", epilog=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--job",  help="Single job description .txt file")
    p.add_argument("--jobs", help="Folder of job description .txt files (bulk mode)")
    p.add_argument("--cvs",  nargs="+", help="CV files or folder (.pdf .docx .txt)")
    p.add_argument("--test-results", help="JSON file: {email: {score, answers}}")
    p.add_argument("--no-email", action="store_true", help="Skip sending test emails")
    p.add_argument("--seed",     action="store_true", help="Seed test database and exit")
    args = p.parse_args()

    if args.seed:
        seed(); print("Done."); return

    if not args.cvs:
        p.print_help(); sys.exit(1)
    if not args.job and not args.jobs:
        print("  ✗ Provide --job <file> or --jobs <folder>")
        sys.exit(1)

    # Collect job files
    job_files = []
    if args.job:
        job_files = collect_jobs([args.job])
    if args.jobs:
        job_files += collect_jobs([args.jobs])

    if not job_files:
        print("  ✗ No job files found"); sys.exit(1)

    run(job_files, args.cvs, args.test_results, args.no_email)


if __name__ == "__main__":
    main()
