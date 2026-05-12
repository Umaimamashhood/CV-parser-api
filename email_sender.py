"""
email_sender.py
───────────────
Sends the technical assessment test to shortlisted candidates via Gmail.

The email contains the full test — all questions formatted nicely in HTML.
Candidates reply to the email with their answers.

To enable email sending, fill in SMTP_USER and SMTP_PASSWORD in .env.
If not configured, the pipeline skips email and logs a message instead.
(You can still score candidates manually using --test-results flag.)

Gmail setup:
  1. myaccount.google.com → Security → Enable 2-Step Verification
  2. Search "App Passwords" → Generate for "Mail" → copy 16-char code
  3. Paste that code as SMTP_PASSWORD in .env  (NOT your real Gmail password)
"""

import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime
from config import SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, COMPANY_NAME


def _build_question_html(q: dict, number: int) -> str:
    """Format a single question as a styled HTML block."""
    qtype  = q.get("type", "text")
    pts    = q.get("points", 10)
    text   = q.get("question", "")

    # Different border colour per question type
    border_colour = {"mcq": "#6366f1", "coding": "#10b981", "text": "#f59e0b"}.get(qtype, "#6366f1")
    type_label    = {"mcq": "Multiple Choice", "coding": "💻 Coding", "text": "Written Answer"}.get(qtype, "")

    if qtype == "mcq":
        options_html = "".join(
            f'<li style="margin:5px 0;padding:4px 0">{opt}</li>'
            for opt in q.get("options", [])
        )
        answer_area = (
            f'<ul style="margin:10px 0 0 16px;padding:0;list-style:none">{options_html}</ul>'
            f'<p style="margin:10px 0 0;color:#6b7280;font-size:13px">Your answer: ___</p>'
        )
    elif qtype == "coding":
        answer_area = (
            '<div style="background:#1e1e2e;color:#a6e3a1;padding:14px;border-radius:6px;'
            'font-family:\'Courier New\',monospace;font-size:13px;margin-top:10px;min-height:100px">'
            '// Write your code here\n\n\n</div>'
        )
    else:
        answer_area = (
            '<div style="border:1px solid #d1d5db;min-height:100px;border-radius:6px;'
            'padding:10px;margin-top:10px;background:#fafafa"> </div>'
        )

    return f"""
    <div style="margin-bottom:24px;padding:18px;background:#f9fafb;
                border-left:4px solid {border_colour};border-radius:6px">
      <div style="display:flex;justify-content:space-between;align-items:flex-start;margin-bottom:6px">
        <p style="font-weight:700;margin:0;color:#111827;font-size:15px">Q{number}. {text}</p>
        <span style="font-size:11px;color:#6b7280;white-space:nowrap;margin-left:12px">
          {pts} pts &nbsp;·&nbsp; {type_label}
        </span>
      </div>
      {answer_area}
    </div>"""


def _build_email_html(candidate_name: str, test: dict, job_title: str) -> tuple:
    """Build the email subject and HTML body."""
    questions   = test.get("questions", [])
    total_pts   = sum(q.get("points", 10) for q in questions)
    duration    = test.get("duration_minutes", 60)
    test_title  = test.get("title", "Technical Assessment")

    questions_html = "".join(_build_question_html(q, i) for i, q in enumerate(questions, 1))

    subject = f"Technical Assessment — {job_title} | {COMPANY_NAME}"

    html = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"></head>
<body style="font-family:'Segoe UI',Arial,sans-serif;max-width:700px;margin:0 auto;
             background:#ffffff;color:#111827">

  <!-- Header -->
  <div style="background:linear-gradient(135deg,#4f46e5,#7c3aed);padding:28px 36px">
    <h1 style="color:white;margin:0;font-size:22px;font-weight:700">{COMPANY_NAME}</h1>
    <p style="color:#c7d2fe;margin:6px 0 0;font-size:14px">Technical Assessment Invitation</p>
  </div>

  <!-- Body -->
  <div style="padding:32px 36px">
    <p style="font-size:18px;font-weight:600;margin:0 0 12px">Hello {candidate_name},</p>
    <p style="color:#4b5563;line-height:1.7;margin:0 0 12px">
      Congratulations! After reviewing your CV, you've been <strong>shortlisted</strong>
      for the <strong>{job_title}</strong> position at {COMPANY_NAME}.
    </p>
    <p style="color:#4b5563;line-height:1.7;margin:0 0 24px">
      The next step is a technical assessment. Please complete it and
      <strong>reply to this email</strong> with your answers.
    </p>

    <!-- Stats bar -->
    <div style="background:#f3f4f6;border-radius:10px;padding:16px 20px;
                display:flex;text-align:center;margin-bottom:24px">
      <div style="flex:1;border-right:1px solid #e5e7eb">
        <div style="font-size:28px;font-weight:800;color:#4f46e5">{duration}</div>
        <div style="font-size:12px;color:#6b7280;margin-top:2px">Minutes</div>
      </div>
      <div style="flex:1;border-right:1px solid #e5e7eb">
        <div style="font-size:28px;font-weight:800;color:#4f46e5">{len(questions)}</div>
        <div style="font-size:12px;color:#6b7280;margin-top:2px">Questions</div>
      </div>
      <div style="flex:1">
        <div style="font-size:28px;font-weight:800;color:#4f46e5">{total_pts}</div>
        <div style="font-size:12px;color:#6b7280;margin-top:2px">Total Points</div>
      </div>
    </div>

    <!-- Instructions -->
    <div style="background:#fffbeb;border:1px solid #fcd34d;border-radius:8px;
                padding:14px 16px;margin-bottom:28px;font-size:14px;line-height:1.6">
      <strong>📋 How to submit your answers:</strong><br>
      Reply to this email with your answers numbered clearly (Q1, Q2, Q3…).<br>
      For coding questions, paste your code directly into the reply.<br>
      You may use any IDE, editor, or online tool you like.
    </div>

    <!-- Questions -->
    <h2 style="font-size:18px;border-bottom:2px solid #e5e7eb;padding-bottom:10px;
               margin-bottom:22px;color:#111827">{test_title}</h2>

    {questions_html}

    <!-- Footer note -->
    <div style="background:#f0fdf4;border:1px solid #86efac;border-radius:8px;
                padding:14px 16px;margin-top:8px;font-size:14px;color:#166534;line-height:1.6">
      <strong>✅ Good luck!</strong> Take your time and reply when you're done.
      If you have any questions, just reply to this email.
    </div>

    <p style="margin-top:28px;color:#374151;font-weight:600;line-height:1.6">
      Best of luck,<br>
      {COMPANY_NAME} Hiring Team
    </p>
  </div>

  <!-- Footer -->
  <div style="background:#f9fafb;padding:14px;text-align:center;
              font-size:12px;color:#9ca3af;border-top:1px solid #e5e7eb">
    Sent {datetime.now().strftime("%B %d, %Y")} &nbsp;·&nbsp; {COMPANY_NAME}
  </div>

</body></html>"""

    return subject, html


def send_test_to(email: str, name: str, test: dict, job_title: str) -> bool:
    """
    Send the test to one candidate. Returns True on success.
    Returns False (without crashing) if email is not configured.
    """
    if not SMTP_USER or not SMTP_PASSWORD or SMTP_PASSWORD == "your_16char_app_password":
        print(f"    ⚠  Email not configured — skipping {email}")
        print(f"       Fill SMTP_USER + SMTP_PASSWORD in .env to enable email sending")
        return False

    try:
        subject, html = _build_email_html(name, test, job_title)

        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"]    = f"{COMPANY_NAME} <{SMTP_USER}>"
        msg["To"]      = email
        msg.attach(MIMEText(html, "html"))

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASSWORD)
            server.sendmail(SMTP_USER, email, msg.as_string())

        print(f"    ✓ Test emailed to {email}")
        return True

    except Exception as e:
        print(f"    ✗ Email failed ({email}): {e}")
        return False


def send_all_tests(shortlisted: list, job_title: str) -> list:
    """
    Send the right test to every shortlisted candidate.
    Updates each candidate dict with test_sent and test_sent_at fields.
    """
    print(f"\n  Sending tests to {len(shortlisted)} shortlisted candidates...")

    for candidate in shortlisted:
        name  = candidate.get("candidate_name", "Candidate")
        email = candidate.get("candidate_email", "")
        test  = candidate.get("matched_test")

        if not email:
            print(f"    ⚠  No email address found for {name} — cannot send test")
            candidate["test_sent"] = False
            continue

        if not test:
            print(f"    ⚠  No matching test found for {name} — skipping")
            candidate["test_sent"] = False
            continue

        print(f"    → Sending '{test.get('title', 'test')}' to {name} <{email}>")
        sent = send_test_to(email, name, test, job_title)

        candidate["test_sent"]    = sent
        candidate["test_sent_at"] = datetime.now().isoformat() if sent else None

    return shortlisted
