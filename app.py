"""
app.py
──────
Flask web interface for the CV Parser hiring system.
Drop this file into the same folder as main.py and run:
  python app.py
"""

import json
import os
import threading
from pathlib import Path
from datetime import datetime

from flask import (
    Flask, render_template, request, jsonify,
    send_from_directory, abort, redirect, url_for
)
from werkzeug.utils import secure_filename

import config
from config import CV_DIR, JOBS_DIR, RESULTS_DIR
from database import seed, all_tests, save_run, list_jobs, all_runs, get_run
from main import run, collect_cvs, collect_jobs, load_job_file
from cv_parser import parse_all

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024 * 1024  # 32 MB

ALLOWED_CV   = {".pdf", ".docx", ".txt"}
ALLOWED_JOBS = {".txt"}

# In-memory job tracker: run_id → { status, log, result }
_runs: dict = {}
_lock = threading.Lock()


# ── Helpers ───────────────────────────────────────────────────────────────────

def _allowed(filename: str, allowed: set) -> bool:
    return Path(filename).suffix.lower() in allowed


def _log(run_id: str, msg: str):
    with _lock:
        if run_id in _runs:
            _runs[run_id]["log"].append(msg)


def _run_background(run_id: str, job_files: list, cv_sources: list,
                    test_results_file: str | None, no_email: bool):
    """Execute the hiring run in a background thread."""
    try:
        _log(run_id, "Starting analysis…")

        if not all_tests():
            _log(run_id, "Seeding test bank…")
            seed()

        results = run(job_files, cv_sources, test_results_file, no_email)

        with _lock:
            _runs[run_id]["status"] = "done"
            _runs[run_id]["result"] = results
        _log(run_id, "Analysis complete.")

    except Exception as exc:
        with _lock:
            _runs[run_id]["status"] = "error"
            _runs[run_id]["error"]  = str(exc)
        _log(run_id, f"Error: {exc}")


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    cv_files  = sorted(CV_DIR.glob("*"))
    job_files = sorted(JOBS_DIR.glob("*.txt"))
    runs      = all_runs()
    return render_template(
        "index.html",
        cv_files=cv_files,
        job_files=job_files,
        runs=runs,
        company=config.COMPANY_NAME,
        threshold=config.SHORTLIST_THRESHOLD,
    )


# ── Upload ─────────────────────────────────────────────────────────────────────

@app.route("/upload/cvs", methods=["POST"])
def upload_cvs():
    files = request.files.getlist("files")
    saved, skipped = [], []
    for f in files:
        name = secure_filename(f.filename)
        if _allowed(name, ALLOWED_CV):
            f.save(CV_DIR / name)
            saved.append(name)
        else:
            skipped.append(name)
    return jsonify({"saved": saved, "skipped": skipped})


@app.route("/upload/job", methods=["POST"])
def upload_job():
    f = request.files.get("file")
    if not f:
        return jsonify({"error": "No file provided"}), 400
    name = secure_filename(f.filename)
    if not _allowed(name, ALLOWED_JOBS):
        return jsonify({"error": "Only .txt files are accepted for job descriptions"}), 400
    f.save(JOBS_DIR / name)
    return jsonify({"saved": name})


@app.route("/upload/job-text", methods=["POST"])
def upload_job_text():
    data  = request.json or {}
    title = (data.get("title") or "").strip()
    body  = (data.get("body") or "").strip()
    if not title or not body:
        return jsonify({"error": "Title and description are required"}), 400
    safe  = secure_filename(title.replace(" ", "_")) + ".txt"
    path  = JOBS_DIR / safe
    path.write_text(f"{title}\n\n{body}", encoding="utf-8")
    return jsonify({"saved": safe})


# ── File management ────────────────────────────────────────────────────────────

@app.route("/files/cvs")
def list_cvs():
    files = [
        {"name": f.name, "size": f.stat().st_size, "modified": f.stat().st_mtime}
        for f in sorted(CV_DIR.glob("*"))
        if f.suffix.lower() in ALLOWED_CV
    ]
    return jsonify(files)


@app.route("/files/jobs")
def list_job_files():
    files = [
        {"name": f.name, "size": f.stat().st_size, "modified": f.stat().st_mtime,
         "title": f.read_text(encoding="utf-8", errors="ignore").splitlines()[0].strip()}
        for f in sorted(JOBS_DIR.glob("*.txt"))
    ]
    return jsonify(files)


@app.route("/files/cvs/<name>", methods=["DELETE"])
def delete_cv(name):
    path = CV_DIR / secure_filename(name)
    if path.exists():
        path.unlink()
        return jsonify({"deleted": name})
    return jsonify({"error": "File not found"}), 404


@app.route("/files/jobs/<name>", methods=["DELETE"])
def delete_job(name):
    path = JOBS_DIR / secure_filename(name)
    if path.exists():
        path.unlink()
        return jsonify({"deleted": name})
    return jsonify({"error": "File not found"}), 404


# ── Run management ─────────────────────────────────────────────────────────────

@app.route("/run", methods=["POST"])
def start_run():
    data         = request.json or {}
    job_names    = data.get("jobs", [])
    cv_names     = data.get("cvs", [])
    no_email     = bool(data.get("no_email", True))
    test_results = data.get("test_results_file")

    if not job_names:
        return jsonify({"error": "Select at least one job description"}), 400
    if not cv_names:
        return jsonify({"error": "Select at least one CV"}), 400

    job_files = [str(JOBS_DIR / secure_filename(n)) for n in job_names]
    cv_paths  = [str(CV_DIR  / secure_filename(n)) for n in cv_names]

    # Validate files exist
    missing = [p for p in job_files + cv_paths if not Path(p).exists()]
    if missing:
        return jsonify({"error": f"Files not found: {missing}"}), 400

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")
    with _lock:
        _runs[run_id] = {"status": "running", "log": [], "result": None, "error": None}

    thread = threading.Thread(
        target=_run_background,
        args=(run_id, job_files, cv_paths, test_results, no_email),
        daemon=True,
    )
    thread.start()
    return jsonify({"run_id": run_id})


@app.route("/run/<run_id>/status")
def run_status(run_id):
    with _lock:
        info = _runs.get(run_id)
    if not info:
        # Try persisted DB run
        db_run = get_run(run_id)
        if db_run:
            return jsonify({"status": "done", "log": [], "result": db_run})
        return jsonify({"error": "Run not found"}), 404
    return jsonify({
        "status": info["status"],
        "log":    info["log"],
        "error":  info.get("error"),
        "result": info.get("result"),
    })


@app.route("/runs")
def list_runs_api():
    return jsonify(all_runs())


# ── Reports ────────────────────────────────────────────────────────────────────

@app.route("/results/<filename>")
def serve_report(filename):
    return send_from_directory(str(RESULTS_DIR), filename)


@app.route("/results")
def list_reports():
    reports = sorted(RESULTS_DIR.glob("*.html"), key=lambda f: f.stat().st_mtime, reverse=True)
    return jsonify([
        {"name": r.name, "size": r.stat().st_size, "modified": r.stat().st_mtime}
        for r in reports
    ])


# ── Config check ───────────────────────────────────────────────────────────────

@app.route("/config-status")
def config_status():
    return jsonify({
        "groq_key_set": bool(config.GROQ_API_KEY and config.GROQ_API_KEY != "your_groq_api_key_here"),
        "smtp_set":     bool(config.SMTP_USER),
        "company":      config.COMPANY_NAME,
        "threshold":    config.SHORTLIST_THRESHOLD,
    })


if __name__ == "__main__":
    app.run(debug=True, port=5000)
