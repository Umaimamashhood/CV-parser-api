#  CV Parser API — AI Hiring Pipeline

An end-to-end AI-powered hiring system that parses CVs, scores candidates against job descriptions, checks GitHub profiles, sends technical assessments by email, and generates a full HTML report — all in one pipeline.

---

## What It Does

Upload CVs and a job description → the system handles everything:

1. **Parses CVs** (PDF, DOCX, TXT) and extracts structured data using AI
2. **Scores each candidate** against the job description (0–100)
3. **Shortlists** candidates above your threshold (default: 60/100)
4. **Fetches GitHub profiles** to verify real skills
5. **Sends a technical test** via email to shortlisted candidates
6. **Ranks candidates** with a final weighted score
7. **Generates an HTML report** you can open in any browser

You can run it via the **web UI** (`app.py`) or the **command line** (`main.py`).

---

## Project Structure

```
cv-parser-api/
│
├── app.py               # Flask web interface (upload files, run pipeline, view reports)
├── main.py              # CLI entry point — run the full pipeline from terminal
│
├── cv_parser.py         # Reads PDF/DOCX/TXT files and extracts structured data via AI
├── job_matcher.py       # Scores each CV against a job description (0-100)
├── scoring_engine.py    # Computes final weighted score (job match + test + GitHub)
├── profile_enricher.py  # Fetches GitHub data and runs AI analysis on the candidate
├── github_fetcher.py    # Calls GitHub API to get repos, languages, stars, activity
├── email_sender.py      # Sends technical assessment tests to shortlisted candidates
├── report_generator.py  # Generates a self-contained interactive HTML report
│
├── llm.py               # All AI calls go through here (Groq API — free)
├── database.py          # SQLite/PostgreSQL database layer (SQLAlchemy ORM)
├── config.py            # All settings — reads from .env file
│
├── hiring.db            # SQLite database (auto-created)
├── requirements.txt     # Python dependencies
│
├── uploads/
│   ├── cvs/             # Drop CV files here
│   └── jobs/            # Drop job description .txt files here
│
└── results/             # Generated HTML reports saved here
```

---

## Setup

### 1. Clone and install

```bash
git clone https://github.com/Umaimamashhood/CV-parser-api
cd CV-parser-api
pip install -r requirements.txt
```

### 2. Create a `.env` file

Create a file called `.env` in the project root:

```env
# Required — get a free key at console.groq.com
GROQ_API_KEY=your_groq_api_key_here

# Optional — fill in to enable email sending
SMTP_USER=yourname@gmail.com
SMTP_PASSWORD=your_16_char_app_password

# Optional — customize
COMPANY_NAME=Your Company Name
SHORTLIST_THRESHOLD=60

# Optional — defaults to SQLite
# DATABASE_URL=postgresql://user:pass@localhost/hiring
```

> **Gmail app password:** Go to [myaccount.google.com](https://myaccount.google.com) → Security → 2-Step Verification → App Passwords → generate one for "Mail". Use that 16-character code as `SMTP_PASSWORD`.

### 3. Get a free Groq API key

Go to [console.groq.com](https://console.groq.com), sign up (free), and create an API key. No credit card needed.

---

## Running the Web UI

```bash
python app.py
```

Open [http://localhost:5000](http://localhost:5000) in your browser.

From the web interface you can:
- Upload CVs (PDF, DOCX, TXT — up to 32 MB)
- Upload job descriptions (as `.txt` files) or paste text directly
- Select which CVs and jobs to process
- Start a pipeline run and watch logs in real time
- View and download generated HTML reports

---

## Running from the Command Line

**Single job:**
```bash
python main.py --job uploads/jobs/react_developer.txt --cvs uploads/cvs/
```

**Multiple jobs at once:**
```bash
python main.py --jobs uploads/jobs/ --cvs uploads/cvs/
```

**Skip sending emails:**
```bash
python main.py --job uploads/jobs/react_developer.txt --cvs uploads/cvs/ --no-email
```

**With test results already collected:**
```bash
python main.py --job uploads/jobs/react_developer.txt --cvs uploads/cvs/ --test-results scores.json
```

**Seed the test bank (first-time setup):**
```bash
python main.py --seed
```

---

## Job Description Format

Job descriptions are plain `.txt` files. The first line becomes the job title:

```
Senior React Developer

We are looking for a React developer with 3+ years of experience...
Required skills: React, TypeScript, Node.js, PostgreSQL
Location: Karachi, Pakistan
```

---

## How Scoring Works

Each shortlisted candidate gets a **final score out of 100**, weighted like this:

| Component | Weight | What it measures |
|---|---|---|
| Job Match | 40% | How well CV skills and experience match the job |
| Technical Test | 30% | Score from the emailed assessment |
| Profile Quality | 20% | GitHub activity, real projects, career trajectory |
| Location + Language | 10% | Location fit and communication skills |

If a candidate hasn't submitted their test yet, the system uses a proxy score based on their CV skills match.

**Tiers:**
- **Tier A** — 85–100 → Strong Hire
- **Tier B** — 70–84 → Hire
- **Tier C** — 55–69 → Maybe
- **Tier D** — below 55 → No Hire

---

## Technical Tests

The system has a built-in test bank with assessments for 5 roles. It automatically picks the right test based on the job description:

| Test | For roles involving |
|---|---|
| React Frontend | React, JavaScript, TypeScript, Next.js |
| Python Backend | Django, FastAPI, Flask, REST APIs |
| Data Scientist | ML, NLP, Pandas, TensorFlow, PyTorch |
| Full Stack | Node.js, MongoDB, Docker, MERN |
| Mobile Developer | Flutter, React Native, Android, iOS |

Each test includes multiple choice, written answer, and coding questions. Tests are emailed as styled HTML directly to the candidate.

---

## Database

The app uses **SQLite by default** (no setup needed — the `hiring.db` file is created automatically).

To switch to PostgreSQL or MySQL, set `DATABASE_URL` in your `.env`:

```env
DATABASE_URL=postgresql://user:password@localhost:5432/hiring
```

**What gets stored:**

| Table | Contains |
|---|---|
| `jobs` | Job descriptions |
| `tests` | Technical assessment questions |
| `candidates` | Candidate profiles, contact info, test scores |
| `runs` | Pipeline run history and results |
| `run_candidates` | Per-candidate results for each run |

---

## GitHub Integration

When a candidate's CV includes a GitHub URL, the system automatically:
- Fetches all their public repositories (non-forks only)
- Checks which languages they actually use vs. what they listed on their CV
- Looks for repos relevant to the specific job
- Calculates a **GitHub score (0–100)** based on repo count, stars, language match, and recent activity

> Uses the free GitHub public API — no API key needed. Limit: 60 requests/hour.

---

## The HTML Report

After each run, an interactive HTML report is saved in the `results/` folder. It includes:
- Candidate cards ranked by final score
- Skills matched/missing at a glance
- GitHub stats and activity
- Filter by tier (A/B/C/D) or hire decision
- Search by name
- "Schedule Interview" button that opens a pre-filled email
- Expandable test answers section
- Fully self-contained — works offline, shareable as a single file

---

## Requirements

- Python 3.10+
- A free [Groq API key](https://console.groq.com) (uses `llama-3.3-70b-versatile`)
- Gmail account with App Password (only needed to send test emails)

**Key Python packages:**
```
flask, sqlalchemy, groq, pdfplumber, pymupdf, PyPDF2, python-docx, python-dotenv
```

Install everything with:
```bash
pip install -r requirements.txt
```

---

## Common Issues

**"GROQ_API_KEY missing"** → Add your key to `.env` (get one free at console.groq.com)

**"Could not extract text from PDF"** → The PDF is probably a scanned image. Ask the candidate to send a digital PDF or .docx file.

**Email not sending** → Make sure `SMTP_USER` and `SMTP_PASSWORD` are set in `.env`, and that `SMTP_PASSWORD` is a Gmail App Password (not your regular Gmail password).

**GitHub user not found** → The CV had an incorrect or private GitHub URL. The pipeline continues without GitHub data.

**Rate limit from Groq** → The system automatically waits and retries. If it keeps happening, you've hit the free tier limit — wait a few minutes.
