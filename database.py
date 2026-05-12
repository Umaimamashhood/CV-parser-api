"""
database.py  —  SQL Database Layer
Uses SQLAlchemy ORM. Works with SQLite, PostgreSQL, and MySQL.
Set DATABASE_URL in .env to switch databases.
"""

import json
from datetime import datetime
from contextlib import contextmanager

from sqlalchemy import (
    create_engine, Column, String, Integer, Float,
    Boolean, Text, DateTime, ForeignKey, Index
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship
from sqlalchemy.pool import StaticPool

from config import DATABASE_URL

# ── Engine ────────────────────────────────────────────────────────────────────

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )
else:
    engine = create_engine(DATABASE_URL, echo=False)

SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)
Base = declarative_base()


# ── Models ────────────────────────────────────────────────────────────────────

class Job(Base):
    __tablename__ = "jobs"
    id          = Column(String(32),  primary_key=True)
    title       = Column(String(255), nullable=False)
    description = Column(Text,        nullable=False)
    file_path   = Column(String(500), nullable=True)
    created_at  = Column(DateTime,    default=datetime.utcnow)
    runs        = relationship("Run", back_populates="job", lazy="dynamic")

    def to_dict(self, include_description=True):
        d = {"id": self.id, "title": self.title, "file_path": self.file_path,
             "created_at": self.created_at.isoformat() if self.created_at else None}
        if include_description:
            d["description"] = self.description
        return d


class Test(Base):
    __tablename__ = "tests"
    key               = Column(String(100), primary_key=True)
    title             = Column(String(255), nullable=False)
    duration_minutes  = Column(Integer,     default=60)
    keywords_json     = Column(Text,        nullable=True)
    questions_json    = Column(Text,        nullable=False)
    updated_at        = Column(DateTime,    default=datetime.utcnow, onupdate=datetime.utcnow)

    @property
    def keywords(self):
        try: return json.loads(self.keywords_json) if self.keywords_json else []
        except: return []

    @property
    def questions(self):
        try: return json.loads(self.questions_json) if self.questions_json else []
        except: return []

    def to_dict(self):
        return {"key": self.key, "title": self.title,
                "duration_minutes": self.duration_minutes,
                "keywords": self.keywords, "questions": self.questions,
                "updated_at": self.updated_at.isoformat() if self.updated_at else None}


class Candidate(Base):
    __tablename__ = "candidates"
    email              = Column(String(255), primary_key=True)
    name               = Column(String(255), nullable=True)
    phone              = Column(String(50),  nullable=True)
    city               = Column(String(100), nullable=True)
    country            = Column(String(100), nullable=True)
    linkedin           = Column(String(500), nullable=True)
    github             = Column(String(500), nullable=True)
    test_score         = Column(Float,       nullable=True)
    test_answers_json  = Column(Text,        nullable=True)
    test_submitted_at  = Column(DateTime,    nullable=True)
    cv_data_json       = Column(Text,        nullable=True)
    created_at         = Column(DateTime,    default=datetime.utcnow)
    updated_at         = Column(DateTime,    default=datetime.utcnow, onupdate=datetime.utcnow)
    run_results        = relationship("RunCandidate", back_populates="candidate", lazy="dynamic")

    @property
    def test_answers(self):
        try: return json.loads(self.test_answers_json) if self.test_answers_json else {}
        except: return {}

    @property
    def cv_data(self):
        try: return json.loads(self.cv_data_json) if self.cv_data_json else {}
        except: return {}

    def to_dict(self):
        return {
            "email": self.email, "name": self.name, "phone": self.phone,
            "city": self.city, "country": self.country,
            "linkedin": self.linkedin, "github": self.github,
            "test_score": self.test_score, "test_answers": self.test_answers,
            "test_submitted_at": self.test_submitted_at.isoformat() if self.test_submitted_at else None,
            "cv_data": self.cv_data,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class Run(Base):
    __tablename__ = "runs"
    id            = Column(String(64),  primary_key=True)
    job_id        = Column(String(32),  ForeignKey("jobs.id"), nullable=True)
    job_title     = Column(String(255), nullable=True)
    cv_count      = Column(Integer,     default=0)
    parsed_count  = Column(Integer,     default=0)
    shortlisted   = Column(Integer,     default=0)
    ranked_count  = Column(Integer,     default=0)
    status        = Column(String(20),  default="running")
    error_message = Column(Text,        nullable=True)
    html_report   = Column(String(500), nullable=True)
    rejected_json = Column(Text,        nullable=True)
    started_at    = Column(DateTime,    default=datetime.utcnow)
    completed_at  = Column(DateTime,    nullable=True)
    job        = relationship("Job",          back_populates="runs")
    candidates = relationship("RunCandidate", back_populates="run", lazy="dynamic")

    @property
    def rejected(self):
        try: return json.loads(self.rejected_json) if self.rejected_json else []
        except: return []

    def to_dict(self, include_candidates=True):
        d = {
            "run_id": self.id, "job_id": self.job_id, "job_title": self.job_title,
            "cv_count": self.cv_count, "parsed_count": self.parsed_count,
            "shortlisted": self.shortlisted, "ranked_count": self.ranked_count,
            "status": self.status, "error": self.error_message,
            "html_report": self.html_report, "rejected": self.rejected,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
        }
        if include_candidates:
            d["candidates"] = [rc.to_dict() for rc in self.candidates]
        return d


class RunCandidate(Base):
    __tablename__ = "run_candidates"
    id               = Column(Integer,    primary_key=True, autoincrement=True)
    run_id           = Column(String(64), ForeignKey("runs.id"), nullable=False)
    email            = Column(String(255),ForeignKey("candidates.email"), nullable=True)
    name             = Column(String(255),nullable=True)
    rank             = Column(Integer,    nullable=True)
    final_score      = Column(Float,      nullable=True)
    job_match        = Column(Float,      nullable=True)
    test_score       = Column(Float,      nullable=True)
    tier             = Column(String(2),  nullable=True)
    decision         = Column(String(20), nullable=True)
    shortlisted      = Column(Boolean,    default=True)
    full_result_json = Column(Text,       nullable=True)
    run       = relationship("Run",       back_populates="candidates")
    candidate = relationship("Candidate", back_populates="run_results")
    __table_args__ = (
        Index("idx_rc_run_id", "run_id"),
        Index("idx_rc_email",  "email"),
    )

    @property
    def full_result(self):
        try: return json.loads(self.full_result_json) if self.full_result_json else {}
        except: return {}

    def to_dict(self):
        return {"id": self.id, "run_id": self.run_id, "email": self.email,
                "name": self.name, "rank": self.rank, "final_score": self.final_score,
                "job_match": self.job_match, "test_score": self.test_score,
                "tier": self.tier, "decision": self.decision,
                "shortlisted": self.shortlisted, **self.full_result}


# ── Session context manager ───────────────────────────────────────────────────

@contextmanager
def get_db():
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def init_db():
    Base.metadata.create_all(bind=engine)


# ── Jobs ──────────────────────────────────────────────────────────────────────

def save_job(job_id, title, description, file_path=None):
    with get_db() as db:
        job = db.get(Job, job_id)
        if job:
            job.title = title; job.description = description; job.file_path = file_path
        else:
            db.add(Job(id=job_id, title=title, description=description, file_path=file_path))
    return get_job(job_id)

def get_job(job_id):
    with get_db() as db:
        j = db.get(Job, job_id)
        return j.to_dict() if j else None

def list_jobs():
    with get_db() as db:
        return [j.to_dict(include_description=False) for j in db.query(Job).order_by(Job.created_at.desc()).all()]


# ── Tests ─────────────────────────────────────────────────────────────────────

def save_test(key, test_data):
    with get_db() as db:
        t = db.get(Test, key)
        if t:
            t.title = test_data.get("title", t.title)
            t.duration_minutes = test_data.get("duration_minutes", 60)
            t.keywords_json    = json.dumps(test_data.get("keywords", []))
            t.questions_json   = json.dumps(test_data.get("questions", []))
            t.updated_at       = datetime.utcnow()
        else:
            db.add(Test(key=key, title=test_data.get("title", key),
                        duration_minutes=test_data.get("duration_minutes", 60),
                        keywords_json=json.dumps(test_data.get("keywords", [])),
                        questions_json=json.dumps(test_data.get("questions", []))))

def get_test(key):
    with get_db() as db:
        t = db.get(Test, key)
        return t.to_dict() if t else None

def all_tests():
    with get_db() as db:
        return [t.to_dict() for t in db.query(Test).order_by(Test.key).all()]

def find_best_test(job_desc, job_title):
    tests    = all_tests()
    combined = (job_desc + " " + job_title).lower()
    if not tests: return None
    best, best_score = None, 0
    for test in tests:
        score = sum(1 for kw in test.get("keywords", []) if kw.lower() in combined)
        if score > best_score:
            best, best_score = test, score
    return best if best_score > 0 else None


# ── Candidates ────────────────────────────────────────────────────────────────

def save_candidate(email, data):
    with get_db() as db:
        c = db.get(Candidate, email)
        if c:
            for field in ["name","phone","city","country","linkedin","github"]:
                if data.get(field): setattr(c, field, data[field])
            if data.get("test_score") is not None:
                c.test_score = float(data["test_score"])
            if "test_answers" in data:
                c.test_answers_json = json.dumps(data["test_answers"])
            if "test_submitted_at" in data:
                c.test_submitted_at = datetime.utcnow()
            if "cv_data" in data:
                c.cv_data_json = json.dumps(data["cv_data"])
            c.updated_at = datetime.utcnow()
        else:
            c = Candidate(email=email, name=data.get("name"), phone=data.get("phone"),
                          city=data.get("city"), country=data.get("country"),
                          linkedin=data.get("linkedin"), github=data.get("github"),
                          cv_data_json=json.dumps(data["cv_data"]) if data.get("cv_data") else None)
            if data.get("test_score") is not None:
                c.test_score = float(data["test_score"])
                c.test_answers_json = json.dumps(data.get("test_answers", {}))
                c.test_submitted_at = datetime.utcnow()
            db.add(c)

def get_candidate(email):
    with get_db() as db:
        c = db.get(Candidate, email)
        return c.to_dict() if c else None

def all_candidates():
    with get_db() as db:
        return [c.to_dict() for c in db.query(Candidate).order_by(Candidate.created_at.desc()).all()]

def record_test_submission(email, score, answers):
    save_candidate(email, {"test_score": score, "test_answers": answers, "test_submitted_at": True})


# ── Runs ──────────────────────────────────────────────────────────────────────

def create_run(run_id, job_id, job_title, cv_count):
    with get_db() as db:
        db.add(Run(id=run_id, job_id=job_id, job_title=job_title,
                   cv_count=cv_count, status="running"))

def update_run_status(run_id, status, error=None, html_report=None):
    with get_db() as db:
        r = db.get(Run, run_id)
        if r:
            r.status = status
            if error:        r.error_message = error
            if html_report:  r.html_report   = html_report
            if status in ("complete", "failed"):
                r.completed_at = datetime.utcnow()

def save_run(run_id, data):
    with get_db() as db:
        r = db.get(Run, run_id)
        if not r:
            r = Run(id=run_id); db.add(r)
        r.job_id       = data.get("job_id")
        r.job_title    = data.get("job_title")
        r.cv_count     = data.get("cv_count", 0)
        r.parsed_count = data.get("parsed_count", 0)
        r.shortlisted  = data.get("shortlisted", 0)
        r.ranked_count = data.get("ranked_count", 0)
        r.status       = data.get("status", "complete")
        r.error_message= data.get("error")
        r.html_report  = data.get("html_report")
        r.rejected_json= json.dumps(data.get("rejected", []))
        r.completed_at = datetime.utcnow()

        for c in data.get("candidates", []):
            email = c.get("email", "")
            if email:
                cv = c.get("contact", {})
                save_candidate(email, {"name": c.get("name"), "phone": cv.get("phone"),
                                       "city": cv.get("city"), "country": cv.get("country"),
                                       "linkedin": cv.get("linkedin"), "github": cv.get("github")})
            rc = RunCandidate(
                run_id=run_id, email=email or None, name=c.get("name"),
                rank=c.get("rank"), final_score=c.get("final"),
                job_match=c.get("job_match", {}).get("score") if c.get("job_match") else None,
                test_score=c.get("test", {}).get("score") if c.get("test") else None,
                tier=c.get("tier"), decision=c.get("decision"),
                shortlisted=True, full_result_json=json.dumps(c))
            db.add(rc)

def get_run(run_id):
    with get_db() as db:
        r = db.get(Run, run_id)
        return r.to_dict() if r else None

def all_runs():
    with get_db() as db:
        return [r.to_dict(include_candidates=False)
                for r in db.query(Run).order_by(Run.started_at.desc()).all()]


# ── Seed ─────────────────────────────────────────────────────────────────────

def seed():
    save_test("react_frontend", {
        "title": "React Frontend Developer Assessment", "duration_minutes": 45,
        "keywords": ["react","frontend","javascript","jsx","next.js","redux","vue","angular","typescript","css","html","ui","ux","tailwind"],
        "questions": [
            {"id":"q1","type":"mcq","points":10,"question":"What is the virtual DOM in React?",
             "options":["A) Replaces browser DOM","B) Lightweight copy for minimal updates","C) Stores state","D) Handles routing"],"answer":"B"},
            {"id":"q2","type":"mcq","points":10,"question":"Which hook runs after every render?",
             "options":["A) useState","B) useRef","C) useEffect","D) useMemo"],"answer":"C"},
            {"id":"q3","type":"mcq","points":10,"question":"What does useMemo solve?",
             "options":["A) Memoize callback","B) Avoid expensive recalculations","C) Store mutable ref","D) Batch updates"],"answer":"B"},
            {"id":"q4","type":"mcq","points":10,"question":"What is prop drilling and the fix?",
             "options":["A) Passing too deep; use Context API","B) Too many props","C) Performance issue","D) Cannot be fixed"],"answer":"A"},
            {"id":"q5","type":"text","points":20,"question":"Controlled vs uncontrolled components. When use each?"},
            {"id":"q6","type":"coding","points":40,"question":"Write <SearchableList> that filters string array in real time. Use hooks."},
        ]
    })
    save_test("python_backend", {
        "title": "Python Backend Developer Assessment", "duration_minutes": 60,
        "keywords": ["python","backend","django","fastapi","flask","rest","api","postgresql","celery","redis","microservices"],
        "questions": [
            {"id":"q1","type":"mcq","points":10,"question":"List vs tuple in Python?",
             "options":["A) Lists faster","B) Lists mutable, tuples immutable","C) Tuples hold more","D) No difference"],"answer":"B"},
            {"id":"q2","type":"mcq","points":10,"question":"HTTP status for resource creation?",
             "options":["A) 200","B) 201","C) 204","D) 302"],"answer":"B"},
            {"id":"q3","type":"text","points":20,"question":"Explain Python async/await. When to use it?"},
            {"id":"q4","type":"text","points":20,"question":"N+1 query problem in Django ORM? How to fix?"},
            {"id":"q5","type":"coding","points":40,"question":"FastAPI POST /users — validate name+email, store, return 201/400/409."},
        ]
    })
    save_test("data_scientist", {
        "title": "Data Scientist / ML Engineer Assessment", "duration_minutes": 60,
        "keywords": ["data science","machine learning","ml","ai","nlp","deep learning","pandas","numpy","scikit","tensorflow","pytorch"],
        "questions": [
            {"id":"q1","type":"mcq","points":10,"question":"What is overfitting?",
             "options":["A) Good train bad test","B) Too simple","C) Slow training","D) Too much memory"],"answer":"A"},
            {"id":"q2","type":"mcq","points":10,"question":"Prevents overfitting in neural nets?",
             "options":["A) More layers","B) Dropout","C) Higher LR","D) Remove validation"],"answer":"B"},
            {"id":"q3","type":"text","points":20,"question":"Precision vs recall. When prioritise recall?"},
            {"id":"q4","type":"coding","points":30,"question":"Load CSV, fill missing values, encode categorical, split 80/20."},
            {"id":"q5","type":"text","points":30,"question":"Design sentiment analysis pipeline end-to-end."},
        ]
    })
    save_test("fullstack", {
        "title": "Full Stack Developer Assessment", "duration_minutes": 60,
        "keywords": ["full stack","fullstack","node","express","mongodb","mern","docker","devops","aws"],
        "questions": [
            {"id":"q1","type":"mcq","points":10,"question":"What is Node.js event loop?",
             "options":["A) Synchronous","B) Non-blocking I/O","C) Scheduler","D) GC"],"answer":"B"},
            {"id":"q2","type":"text","points":20,"question":"REST vs GraphQL trade-offs?"},
            {"id":"q3","type":"coding","points":30,"question":"Express POST /users — validate, save, return 201/400."},
            {"id":"q4","type":"mcq","points":10,"question":"Main benefit of Docker?",
             "options":["A) Faster","B) Consistent environments","C) Replaces Git","D) DB optimize"],"answer":"B"},
            {"id":"q5","type":"text","points":30,"question":"Architect real-time chat for 10k users."},
        ]
    })
    save_test("mobile_dev", {
        "title": "Mobile Developer Assessment", "duration_minutes": 45,
        "keywords": ["mobile","android","ios","flutter","react native","swift","kotlin","dart"],
        "questions": [
            {"id":"q1","type":"mcq","points":15,"question":"Flutter advantage over React Native?",
             "options":["A) Native widgets","B) Own rendering engine","C) Smaller apps","D) More packages"],"answer":"B"},
            {"id":"q2","type":"text","points":25,"question":"setState vs Provider vs Bloc in Flutter?"},
            {"id":"q3","type":"coding","points":40,"question":"Flutter widget fetching users from API in ListView with loading/error."},
            {"id":"q4","type":"text","points":20,"question":"How to reduce APK/IPA size and improve startup time?"},
        ]
    })
    print("✓ Test bank seeded: React, Python Backend, Data Science, Full Stack, Mobile")


# Auto-create tables on import
init_db()

if __name__ == "__main__":
    seed()
    print(f"DB: {DATABASE_URL}")
    print(f"Tests: {len(all_tests())} | Jobs: {len(list_jobs())} | Candidates: {len(all_candidates())} | Runs: {len(all_runs())}")
