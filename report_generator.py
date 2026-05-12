"""
report_generator.py
───────────────────
Generates a fully interactive single-file HTML report.

The report is self-contained — one .html file you can open in any browser,
share with your team, or email. No server needed.

Features:
  - Candidate cards with full details, scores, GitHub stats
  - Filter by tier (A/B/C/D) and hire recommendation
  - Sort by final score, job match, or test score
  - Search by name
  - "Select candidates" checkboxes → bulk email test button
  - Per-candidate "Schedule Interview" button (opens pre-filled email)
  - Expandable test answer section
  - Print-friendly layout
"""

import json
from datetime import datetime


TIER_COLOR  = {"A": "#22c55e", "B": "#3b82f6", "C": "#f59e0b", "D": "#ef4444"}
HIRE_ICON   = {"Strong Hire": "🌟", "Hire": "✅", "Maybe": "🤔", "No Hire": "❌"}


def _pill(text: str, kind: str = "default") -> str:
    styles = {
        "matched": ("rgba(34,197,94,.15)",  "#22c55e", "rgba(34,197,94,.3)"),
        "missing": ("rgba(239,68,68,.12)",  "#ef4444", "rgba(239,68,68,.25)"),
        "bonus":   ("rgba(99,102,241,.15)", "#a5b4fc", "rgba(99,102,241,.3)"),
        "focus":   ("rgba(245,158,11,.12)", "#fbbf24", "rgba(245,158,11,.3)"),
        "default": ("rgba(255,255,255,.06)","#94a3b8", "rgba(255,255,255,.1)"),
    }
    bg, col, brd = styles.get(kind, styles["default"])
    return (f'<span style="background:{bg};color:{col};border:1px solid {brd};'
            f'padding:3px 10px;border-radius:20px;font-size:12px;font-weight:500;'
            f'display:inline-block;margin:2px">{text}</span>')


def _score_bar(label: str, raw: int, weight_pct: int) -> str:
    col = "#22c55e" if raw >= 80 else "#f59e0b" if raw >= 60 else "#ef4444"
    return f"""
    <div style="margin-bottom:10px">
      <div style="display:flex;justify-content:space-between;margin-bottom:3px">
        <span style="font-size:12px;color:#94a3b8">{label} <span style="color:#4b5563">({weight_pct}%)</span></span>
        <span style="font-family:monospace;font-size:12px;color:#e2e8f0;font-weight:600">{raw}</span>
      </div>
      <div style="height:6px;background:rgba(255,255,255,.07);border-radius:3px;overflow:hidden">
        <div style="width:{raw}%;height:100%;background:{col};border-radius:3px;
                    transition:width 0.8s ease"></div>
      </div>
    </div>"""


def _github_section(gh: dict) -> str:
    if not gh or gh.get("error"):
        msg = gh.get("error", "No GitHub profile linked") if gh else "No GitHub profile linked"
        return f'<div style="color:#64748b;font-size:13px;font-style:italic">{msg}</div>'

    langs_html = " ".join(
        f'<span style="background:rgba(129,140,248,.15);color:#818cf8;border:1px solid rgba(129,140,248,.3);'
        f'padding:2px 8px;border-radius:4px;font-size:11px">{l}</span>'
        for l in gh.get("top_languages", [])[:5]
    )

    repos_html = ""
    for repo in gh.get("recent_repos", [])[:3]:
        stars = repo.get("stars", 0)
        star_str = f"⭐ {stars}" if stars > 0 else ""
        lang = repo.get("language") or ""
        repos_html += f"""
        <div style="padding:8px 0;border-bottom:1px solid rgba(255,255,255,.05)">
          <div style="display:flex;justify-content:space-between;align-items:center">
            <span style="font-size:13px;color:#e2e8f0;font-weight:500">{repo.get("name","")}</span>
            <span style="font-size:11px;color:#f59e0b">{star_str}</span>
          </div>
          <div style="font-size:11px;color:#64748b;margin-top:2px">
            {repo.get("description","") or ""} {f"· {lang}" if lang else ""}
          </div>
        </div>"""

    return f"""
    <div style="display:flex;gap:16px;margin-bottom:12px;flex-wrap:wrap">
      <div style="text-align:center">
        <div style="font-family:monospace;font-size:18px;font-weight:700;color:#818cf8">{gh.get("public_repos",0)}</div>
        <div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em">Repos</div>
      </div>
      <div style="text-align:center">
        <div style="font-family:monospace;font-size:18px;font-weight:700;color:#f59e0b">{gh.get("total_stars",0)}</div>
        <div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em">Stars</div>
      </div>
      <div style="text-align:center">
        <div style="font-family:monospace;font-size:18px;font-weight:700;color:#22c55e">{gh.get("followers",0)}</div>
        <div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em">Followers</div>
      </div>
      <div style="flex:1;min-width:120px">
        <div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em;margin-bottom:5px">TOP LANGUAGES</div>
        <div>{langs_html}</div>
      </div>
    </div>
    <div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em;margin-bottom:6px">RECENT REPOS</div>
    {repos_html}
    <a href="https://github.com/{gh.get('username','')}" target="_blank"
       style="display:inline-block;margin-top:10px;font-size:12px;color:#818cf8;text-decoration:none">
      → View full GitHub profile ↗
    </a>"""


def _test_answers_section(test: dict) -> str:
    answers = test.get("answers", {})
    if not answers:
        if test.get("sent"):
            return '<div style="color:#64748b;font-size:13px;font-style:italic">Test sent — awaiting submission</div>'
        return '<div style="color:#64748b;font-size:13px;font-style:italic">No test submitted yet</div>'

    html = ""
    for qid, answer in list(answers.items())[:10]:
        answer_str = str(answer)
        is_code    = "\n" in answer_str or len(answer_str) > 120
        if is_code:
            answer_html = f'<pre style="background:#1e1e2e;color:#a6e3a1;padding:12px;border-radius:6px;font-size:12px;overflow-x:auto;white-space:pre-wrap;margin:6px 0 0">{answer_str}</pre>'
        else:
            answer_html = f'<p style="margin:6px 0 0;font-size:13px;color:#cbd5e1">{answer_str}</p>'
        html += f"""
        <div style="padding:10px 0;border-bottom:1px solid rgba(255,255,255,.06)">
          <span style="font-size:11px;color:#6366f1;font-weight:600;text-transform:uppercase">{qid.upper()}</span>
          {answer_html}
        </div>"""

    score = test.get("score")
    score_badge = ""
    if score is not None:
        col = "#22c55e" if score >= 80 else "#f59e0b" if score >= 60 else "#ef4444"
        score_badge = f'<div style="margin-bottom:12px"><span style="background:rgba(34,197,94,.1);color:{col};border:1px solid {col};padding:4px 14px;border-radius:20px;font-size:13px;font-weight:600">Score: {score}/100</span></div>'
    return score_badge + html


def _build_card(c: dict, idx: int) -> str:
    en   = c.get("enriched", {})
    sc   = c.get("scoring", {})
    jm   = c.get("job_match", {})
    ct   = c.get("contact", {})
    te   = c.get("test", {})
    gh   = c.get("github", {})

    tier   = c.get("tier", "D")
    col    = TIER_COLOR.get(tier, "#6b7280")
    dec    = c.get("decision", "")
    icon   = HIRE_ICON.get(dec, "")
    rank   = c.get("rank", "?")
    final  = c.get("final", 0)

    # Skill pills
    matched_pills = "".join(_pill(s, "matched") for s in jm.get("matched", [])[:8])
    missing_pills = "".join(_pill(s, "missing") for s in jm.get("missing", [])[:5])
    bonus_pills   = "".join(_pill(s, "bonus")   for s in jm.get("bonus",   [])[:4])
    focus_pills   = "".join(_pill(s, "focus")   for s in jm.get("test_focus", [])[:4])

    # Strengths
    str_items = "".join(
        f'<li style="margin:4px 0;font-size:13px;color:#cbd5e1">✦ {s}</li>'
        for s in jm.get("strengths", [])[:4]
    )

    # Red flags
    flags_html = ""
    if jm.get("red_flags"):
        fl = "".join(f'<li style="margin:3px 0;font-size:12px">{f}</li>' for f in jm["red_flags"][:3])
        flags_html = (
            f'<div style="background:rgba(239,68,68,.08);border:1px solid rgba(239,68,68,.2);'
            f'border-radius:8px;padding:12px;margin-top:14px">'
            f'<div style="color:#ef4444;font-size:11px;font-weight:700;text-transform:uppercase;'
            f'letter-spacing:.1em;margin-bottom:6px">⚠ Concerns</div>'
            f'<ul style="margin:0;padding:0 0 0 14px;color:#fca5a5">{fl}</ul></div>'
        )

    # Score bars
    bars_html = ""
    bar_map = {"job_match": ("Job Match", 40), "test": ("Technical Test", 30),
               "profile": ("Profile Quality", 20), "location_lang": ("Location & Language", 10)}
    for key, (label, wpct) in bar_map.items():
        raw = sc.get("breakdown", {}).get(key, {}).get("raw", 0)
        bars_html += _score_bar(label, int(raw), wpct)

    # Contact line
    parts = []
    if ct.get("email"):    parts.append(f'<a href="mailto:{ct["email"]}" style="color:#818cf8;text-decoration:none">{ct["email"]}</a>')
    if ct.get("phone"):    parts.append(ct["phone"])
    if ct.get("linkedin"): parts.append(f'<a href="{ct["linkedin"]}" target="_blank" style="color:#818cf8;text-decoration:none">LinkedIn ↗</a>')
    if ct.get("github"):   parts.append(f'<a href="{ct["github"]}" target="_blank" style="color:#818cf8;text-decoration:none">GitHub ↗</a>')
    loc = ", ".join(filter(None, [ct.get("city"), ct.get("country")]))
    if loc: parts.append(f"📍 {loc}")
    contact_line = " &nbsp;·&nbsp; ".join(parts)

    # Test badge
    ts = te.get("score")
    if ts is not None:
        tc2    = "#22c55e" if ts >= 80 else "#f59e0b" if ts >= 60 else "#ef4444"
        tbadge = f'<span style="background:rgba(34,197,94,.1);color:{tc2};border:1px solid {tc2};padding:3px 10px;border-radius:12px;font-size:12px;font-weight:600">Test: {ts}/100</span>'
    elif te.get("sent"):
        tbadge = '<span style="background:rgba(99,102,241,.1);color:#818cf8;border:1px solid #818cf8;padding:3px 10px;border-radius:12px;font-size:12px">Test Sent ✉</span>'
    else:
        tbadge = '<span style="background:rgba(255,255,255,.06);color:#64748b;border:1px solid rgba(255,255,255,.12);padding:3px 10px;border-radius:12px;font-size:12px">No Test</span>'

    # Key strength chips
    strength_chips = "".join(
        f'<span style="background:rgba(99,102,241,.1);color:#a5b4fc;border:1px solid rgba(99,102,241,.2);'
        f'padding:2px 9px;border-radius:4px;font-size:11px;margin:2px;display:inline-block">{s}</span>'
        for s in en.get("strengths", [])[:4]
    )

    # Next steps
    next_li = "".join(
        f'<li style="margin:5px 0;font-size:13px;color:#94a3b8">→ {s}</li>'
        for s in c.get("next_steps", [])[:3]
    )

    # Interview topics
    topics = " · ".join(en.get("interview_topics", [])[:3])

    # GitHub signal
    gh_signal = en.get("github_signal", "")

    # Escape strings for JS/HTML attributes
    name_safe  = c.get("name", "Unknown").replace("'", "\\'")
    email_safe = ct.get("email", "")
    card_id    = f"card-{idx}"

    return f"""
<div class="candidate-card" id="{card_id}"
     data-tier="{tier}" data-score="{final}"
     data-decision="{dec}" data-name="{c.get('name','').lower()}"
     style="background:#12121a;border:1px solid #2a2a3a;border-left:4px solid {col};
            border-radius:16px;overflow:hidden;margin-bottom:24px;
            transition:border-color .2s,box-shadow .2s">

  <!-- Card Header -->
  <div style="background:#1a1a26;padding:18px 26px;display:flex;align-items:center;
              gap:18px;border-bottom:1px solid #2a2a3a;flex-wrap:wrap">

    <input type="checkbox" class="candidate-checkbox" data-email="{email_safe}"
           data-name="{name_safe}"
           style="width:18px;height:18px;cursor:pointer;accent-color:#6366f1;flex-shrink:0">

    <div style="font-family:monospace;font-size:26px;font-weight:700;color:#374151;min-width:40px">#{rank}</div>

    <div style="flex:1;min-width:200px">
      <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:4px">
        <h2 style="font-size:19px;color:white;margin:0;font-family:'DM Serif Display',serif">{c.get("name","Unknown")}</h2>
        <div style="background:{col};color:white;padding:1px 10px;border-radius:10px;font-size:11px;font-weight:700">Tier {tier}</div>
        {tbadge}
      </div>
      <div style="font-size:12px;color:#64748b;margin-bottom:5px">{contact_line}</div>
      <div style="font-size:13px;color:#94a3b8;font-style:italic">{c.get("pitch","")}</div>
    </div>

    <div style="display:flex;flex-direction:column;align-items:center;gap:6px;flex-shrink:0">
      <div style="width:68px;height:68px;border-radius:50%;border:3px solid {col};
                  display:flex;flex-direction:column;align-items:center;justify-content:center;
                  background:rgba(0,0,0,.4)">
        <span style="font-family:monospace;font-size:20px;font-weight:700;color:white;line-height:1">{final}</span>
        <span style="font-size:9px;color:#6b7280;text-transform:uppercase;letter-spacing:.06em">score</span>
      </div>
      <div style="font-size:12px;text-align:center;color:#e2e8f0">{icon} {dec}</div>
    </div>
  </div>

  <!-- Tabs -->
  <div style="display:flex;border-bottom:1px solid #2a2a3a;background:#141420">
    {''.join(f'<button onclick="switchTab(this,\'{card_id}\',\'{t}\')" data-tab="{t}" class="tab-btn" style="padding:10px 18px;border:none;background:{"#1a1a26" if t=="overview" else "transparent"};color:{"#818cf8" if t=="overview" else "#64748b"};font-size:13px;cursor:pointer;border-bottom:{"2px solid #6366f1" if t=="overview" else "2px solid transparent"};font-family:\'DM Sans\',sans-serif;transition:all .2s">{l}</button>' for t, l in [("overview","Overview"),("github","GitHub"),("test","Test Answers"),("profile","Full Profile")])}
  </div>

  <!-- Tab: Overview -->
  <div data-tab-content="{card_id}-overview" style="display:grid;grid-template-columns:1fr 1fr">
    <div style="padding:22px 26px;border-right:1px solid #2a2a3a">
      <div style="margin-bottom:16px">
        <div class="section-label">SUMMARY</div>
        <p style="font-size:13px;line-height:1.7;color:#cbd5e1;margin:0">{en.get("bio","")}</p>
      </div>
      <div style="margin-bottom:16px">
        <div class="section-label">KEY STRENGTHS</div>
        <div>{strength_chips}</div>
      </div>
      <div style="margin-bottom:14px">
        <div class="section-label">HIGHLIGHTS</div>
        <ul style="margin:0;padding:0;list-style:none">{str_items}</ul>
      </div>
      {flags_html}
      <div style="margin-top:16px">
        <div class="section-label">MATCHED SKILLS</div>
        <div>{matched_pills or "<span style='color:#64748b;font-size:12px'>None identified</span>"}</div>
      </div>
      <div style="margin-top:12px">
        <div class="section-label">MISSING SKILLS</div>
        <div>{missing_pills or "<span style='color:#22c55e;font-size:12px'>None — fully qualified ✓</span>"}</div>
      </div>
      {"<div style='margin-top:12px'><div class='section-label'>BONUS SKILLS</div><div>" + bonus_pills + "</div></div>" if bonus_pills else ""}
      {"<div style='margin-top:12px'><div class='section-label'>TEST FOCUS AREAS</div><div>" + focus_pills + "</div></div>" if focus_pills else ""}
    </div>

    <div style="padding:22px 26px;display:flex;flex-direction:column;gap:16px">
      <div>
        <div class="section-label">SCORE BREAKDOWN</div>
        {bars_html}
      </div>
      <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px">
        {''.join(f'<div style="background:rgba(255,255,255,.03);border:1px solid #2a2a3a;border-radius:8px;padding:9px 12px"><div style="font-size:10px;color:#64748b;text-transform:uppercase;letter-spacing:.08em">{k}</div><div style="font-family:monospace;font-size:13px;font-weight:600;color:white;margin-top:2px">{v}</div></div>' for k,v in [("Level",en.get("level","?")),("Tech Depth",en.get("tech_depth","?")),("Leadership",en.get("leadership","?")),("Test Score",f"{ts}/100" if ts is not None else "N/A")])}
      </div>
      {"<div><div class='section-label'>GITHUB SIGNAL</div><p style='font-size:13px;color:#a5b4fc;margin:0;line-height:1.5'>"+gh_signal+"</p></div>" if gh_signal else ""}
      <div>
        <div class="section-label">INTERVIEW TYPE</div>
        <p style="font-size:13px;color:#cbd5e1;margin:0 0 6px">{c.get("interview_type","Technical Interview")}</p>
        <div class="section-label" style="margin-top:10px">INTERVIEW TOPICS</div>
        <p style="font-size:13px;color:#818cf8;margin:0">{topics or "General technical interview"}</p>
      </div>
      <div>
        <div class="section-label">NEXT STEPS</div>
        <ul style="margin:0;padding:0;list-style:none">{next_li}</ul>
      </div>
      <div style="margin-top:auto;display:flex;flex-direction:column;gap:10px">
        <button onclick="scheduleInterview('{name_safe}','{email_safe}')"
          style="width:100%;padding:12px;background:linear-gradient(135deg,#4f46e5,#7c3aed);
                 color:white;border:none;border-radius:10px;font-size:14px;font-weight:600;
                 cursor:pointer;font-family:\'DM Sans\',sans-serif;transition:opacity .2s"
          onmouseover="this.style.opacity='.85'" onmouseout="this.style.opacity='1'">
          📅 Schedule Interview
        </button>
      </div>
    </div>
  </div>

  <!-- Tab: GitHub -->
  <div data-tab-content="{card_id}-github" style="display:none;padding:22px 26px">
    <div class="section-label" style="margin-bottom:14px">GITHUB PROFILE ANALYSIS</div>
    {_github_section(gh)}
  </div>

  <!-- Tab: Test Answers -->
  <div data-tab-content="{card_id}-test" style="display:none;padding:22px 26px">
    <div class="section-label" style="margin-bottom:14px">TEST SUBMISSION</div>
    {_test_answers_section(te)}
  </div>

  <!-- Tab: Full Profile -->
  <div data-tab-content="{card_id}-profile" style="display:none;padding:22px 26px">
    <div class="section-label" style="margin-bottom:14px">AI VERDICT</div>
    <p style="font-size:14px;color:#e2e8f0;line-height:1.7;margin:0 0 20px;
              border-left:3px solid #6366f1;padding-left:14px">{en.get("verdict","")}</p>

    <div style="display:grid;grid-template-columns:1fr 1fr;gap:16px">
      <div>
        <div class="section-label">TRAJECTORY</div>
        <p style="color:#a5b4fc;font-size:13px;margin:0">{en.get("trajectory","")}</p>
        <div class="section-label" style="margin-top:14px">LOCATION FIT</div>
        <p style="color:#cbd5e1;font-size:13px;margin:0">{en.get("location_fit","")}</p>
        <div class="section-label" style="margin-top:14px">LANGUAGE FIT</div>
        <p style="color:#cbd5e1;font-size:13px;margin:0">{en.get("language_fit","")}</p>
      </div>
      <div>
        <div class="section-label">BEST PROJECT</div>
        {f'<div style="background:rgba(99,102,241,.08);border:1px solid rgba(99,102,241,.2);border-radius:8px;padding:12px"><p style="color:#a5b4fc;font-weight:600;margin:0 0 4px;font-size:14px">{en.get("best_project",{}).get("name","")}</p><p style="color:#94a3b8;font-size:12px;margin:0">{en.get("best_project",{}).get("why","")}</p></div>' if en.get("best_project") else ""}
        <div class="section-label" style="margin-top:14px">POTENTIAL CONCERNS</div>
        <ul style="margin:0;padding:0 0 0 14px">
          {''.join(f"<li style='font-size:12px;color:#fca5a5;margin:3px 0'>{concern}</li>" for concern in en.get("concerns", [])[:3]) or "<li style='font-size:12px;color:#22c55e'>None identified</li>"}
        </ul>
      </div>
    </div>
  </div>

</div>"""


def generate(ranked: list, job_title: str, company: str, out_path: str) -> str:
    """
    Generate the full interactive HTML report.
    ranked:   list of fully scored candidates (from scoring_engine.py)
    out_path: where to save the .html file
    """
    cards = "".join(_build_card(c, i) for i, c in enumerate(ranked))

    now   = datetime.now().strftime("%B %d, %Y at %H:%M")
    total = len(ranked)
    a_cnt = sum(1 for c in ranked if c.get("tier") == "A")
    b_cnt = sum(1 for c in ranked if c.get("tier") == "B")
    sh    = sum(1 for c in ranked if c.get("decision") == "Strong Hire")
    avg   = int(sum(c.get("final", 0) for c in ranked) / total) if total else 0

    # Collect all candidate emails for the bulk send feature
    candidates_json = json.dumps([
        {"name": c.get("name", ""), "email": c.get("contact", {}).get("email", "")}
        for c in ranked
    ])

    stats_html = "".join(
        f'<div style="background:rgba(255,255,255,.05);border:1px solid #2a2a3a;border-radius:10px;'
        f'padding:14px 22px;min-width:90px;text-align:center">'
        f'<div style="font-family:monospace;font-size:26px;font-weight:700;color:#818cf8">{n}</div>'
        f'<div style="font-size:11px;text-transform:uppercase;letter-spacing:.1em;color:#64748b;margin-top:3px">{l}</div></div>'
        for n, l in [(total, "Ranked"), (a_cnt, "Tier A"), (b_cnt, "Tier B"), (sh, "Strong Hire"), (avg, "Avg Score")]
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0">
<title>Hiring Report — {job_title}</title>
<link href="https://fonts.googleapis.com/css2?family=DM+Serif+Display&family=DM+Sans:wght@300;400;500;600&family=JetBrains+Mono:wght@400;600&display=swap" rel="stylesheet">
<style>
  * {{ box-sizing:border-box; margin:0; padding:0 }}
  body {{ font-family:'DM Sans',sans-serif; background:#0a0a0f; color:#e2e8f0; min-height:100vh }}
  .section-label {{ font-size:10px; text-transform:uppercase; letter-spacing:.12em; color:#64748b; margin-bottom:6px; font-weight:600 }}
  .tab-btn:hover {{ color:#e2e8f0 !important; background:#1a1a26 !important }}
  .candidate-card:hover {{ border-color:#6366f1 !important; box-shadow:0 0 0 1px rgba(99,102,241,.3) }}
  @media(max-width:700px) {{
    div[style*="grid-template-columns:1fr 1fr"] {{ display:block !important }}
    div[style*="border-right:1px solid #2a2a3a"] {{ border-right:none !important; border-bottom:1px solid #2a2a3a }}
  }}
  #bulk-bar {{ display:none; position:fixed; bottom:24px; left:50%; transform:translateX(-50%);
              background:#1e1e2e; border:1px solid #6366f1; border-radius:14px;
              padding:14px 24px; z-index:100; display:none; align-items:center; gap:16px;
              box-shadow:0 8px 32px rgba(0,0,0,.5) }}
  .filter-btn {{ padding:7px 16px; border:1px solid #2a2a3a; background:transparent;
                color:#94a3b8; border-radius:8px; cursor:pointer; font-size:13px;
                font-family:'DM Sans',sans-serif; transition:all .2s }}
  .filter-btn.active {{ background:#6366f1; color:white; border-color:#6366f1 }}
  .filter-btn:hover {{ border-color:#6366f1; color:#e2e8f0 }}
  @media print {{
    #controls {{ display:none !important }}
    #bulk-bar {{ display:none !important }}
    .tab-btn {{ display:none !important }}
    div[data-tab-content] {{ display:block !important }}
  }}
</style>
</head>
<body>

<!-- Page Header -->
<div style="background:linear-gradient(135deg,#1a0a3a,#0a1020);border-bottom:1px solid #2a2a3a;padding:36px 48px">
  <p style="font-size:11px;text-transform:uppercase;letter-spacing:.15em;color:#6366f1;margin-bottom:8px">AI HIRING PIPELINE REPORT</p>
  <h1 style="font-family:'DM Serif Display',serif;font-size:2.3rem;color:white;letter-spacing:-.5px">{job_title}</h1>
  <p style="color:#64748b;margin-top:6px;font-size:13px">{company} &nbsp;·&nbsp; Generated {now} &nbsp;·&nbsp; Powered by Groq LLaMA 3.3</p>
  <div style="display:flex;gap:14px;flex-wrap:wrap;margin-top:24px">{stats_html}</div>
</div>

<!-- Controls -->
<div id="controls" style="background:#0f0f1a;border-bottom:1px solid #1a1a2e;padding:14px 48px;
                           display:flex;align-items:center;gap:12px;flex-wrap:wrap;position:sticky;top:0;z-index:50">

  <!-- Search -->
  <input id="search-box" type="text" placeholder="Search by name..."
    oninput="filterCards()"
    style="padding:8px 14px;background:#1a1a26;border:1px solid #2a2a3a;border-radius:8px;
           color:#e2e8f0;font-size:13px;font-family:'DM Sans',sans-serif;outline:none;min-width:200px">

  <!-- Tier filters -->
  <div style="display:flex;gap:6px;flex-wrap:wrap">
    <button class="filter-btn active" onclick="setFilter('tier','all',this)">All Tiers</button>
    <button class="filter-btn" onclick="setFilter('tier','A',this)" style="border-color:#22c55e;color:#22c55e">Tier A</button>
    <button class="filter-btn" onclick="setFilter('tier','B',this)" style="border-color:#3b82f6;color:#3b82f6">Tier B</button>
    <button class="filter-btn" onclick="setFilter('tier','C',this)" style="border-color:#f59e0b;color:#f59e0b">Tier C</button>
  </div>

  <!-- Decision filters -->
  <div style="display:flex;gap:6px;flex-wrap:wrap">
    <button class="filter-btn active" onclick="setFilter('decision','all',this)">All</button>
    <button class="filter-btn" onclick="setFilter('decision','Strong Hire',this)">🌟 Strong Hire</button>
    <button class="filter-btn" onclick="setFilter('decision','Hire',this)">✅ Hire</button>
    <button class="filter-btn" onclick="setFilter('decision','Maybe',this)">🤔 Maybe</button>
  </div>

  <!-- Sort -->
  <select id="sort-select" onchange="sortCards()"
    style="padding:8px 12px;background:#1a1a26;border:1px solid #2a2a3a;border-radius:8px;
           color:#e2e8f0;font-size:13px;font-family:'DM Sans',sans-serif;cursor:pointer">
    <option value="score">Sort: Final Score</option>
    <option value="job_match">Sort: Job Match</option>
    <option value="test">Sort: Test Score</option>
  </select>

  <div style="margin-left:auto;display:flex;gap:8px">
    <button onclick="selectAll()" style="padding:7px 14px;background:rgba(99,102,241,.15);
      border:1px solid rgba(99,102,241,.4);color:#a5b4fc;border-radius:8px;cursor:pointer;
      font-size:12px;font-family:'DM Sans',sans-serif">☑ Select All</button>
    <button onclick="window.print()" style="padding:7px 14px;background:rgba(255,255,255,.06);
      border:1px solid #2a2a3a;color:#94a3b8;border-radius:8px;cursor:pointer;
      font-size:12px;font-family:'DM Sans',sans-serif">🖨 Print</button>
  </div>
</div>

<!-- Candidate Cards -->
<div id="cards-container" style="max-width:1300px;margin:0 auto;padding:32px 24px">
{cards}
</div>

<!-- Bulk Action Bar (appears when candidates are selected) -->
<div id="bulk-bar" style="display:none;position:fixed;bottom:24px;left:50%;transform:translateX(-50%);
  background:#1e1e2e;border:1px solid #6366f1;border-radius:14px;padding:14px 24px;
  z-index:100;align-items:center;gap:16px;box-shadow:0 8px 32px rgba(0,0,0,.5)">
  <span id="bulk-count" style="color:#e2e8f0;font-size:14px;font-weight:500"></span>
  <button onclick="bulkScheduleInterviews()"
    style="padding:9px 20px;background:linear-gradient(135deg,#4f46e5,#7c3aed);color:white;
           border:none;border-radius:8px;cursor:pointer;font-size:13px;font-weight:600;
           font-family:'DM Sans',sans-serif">
    📅 Schedule All Interviews
  </button>
  <button onclick="clearAll()"
    style="padding:9px 14px;background:transparent;border:1px solid #4b5563;color:#94a3b8;
           border-radius:8px;cursor:pointer;font-size:13px;font-family:'DM Sans',sans-serif">
    Clear
  </button>
</div>

<!-- Page Footer -->
<div style="text-align:center;padding:32px;color:#374151;font-size:12px;border-top:1px solid #1a1a26">
  AI Hiring Pipeline &nbsp;·&nbsp; Groq LLaMA 3.3 70B &nbsp;·&nbsp; {now}
</div>

<script>
// ── State ─────────────────────────────────────────────────
var activeFilters = {{ tier: 'all', decision: 'all' }};
var allCandidates = {candidates_json};

// ── Tab switching ─────────────────────────────────────────
function switchTab(btn, cardId, tab) {{
  var card = document.getElementById(cardId);
  // Hide all tab contents for this card
  card.querySelectorAll('[data-tab-content]').forEach(function(el) {{
    el.style.display = 'none';
  }});
  // Show selected tab
  var target = card.querySelector('[data-tab-content="' + cardId + '-' + tab + '"]');
  if (target) target.style.display = tab === 'overview' ? 'grid' : 'block';
  // Update button styles
  card.querySelectorAll('.tab-btn').forEach(function(b) {{
    b.style.background    = 'transparent';
    b.style.color         = '#64748b';
    b.style.borderBottom  = '2px solid transparent';
  }});
  btn.style.background   = '#1a1a26';
  btn.style.color        = '#818cf8';
  btn.style.borderBottom = '2px solid #6366f1';
}}

// ── Filtering ─────────────────────────────────────────────
function setFilter(type, val, btn) {{
  activeFilters[type] = val;
  // Update button styles for this group
  btn.parentElement.querySelectorAll('.filter-btn').forEach(function(b) {{
    b.classList.remove('active');
  }});
  btn.classList.add('active');
  filterCards();
}}

function filterCards() {{
  var search = document.getElementById('search-box').value.toLowerCase();
  document.querySelectorAll('.candidate-card').forEach(function(card) {{
    var tier     = card.dataset.tier;
    var decision = card.dataset.decision;
    var name     = card.dataset.name || '';
    var tierOk   = activeFilters.tier     === 'all' || tier     === activeFilters.tier;
    var decOk    = activeFilters.decision === 'all' || decision === activeFilters.decision;
    var nameOk   = !search || name.includes(search);
    card.style.display = (tierOk && decOk && nameOk) ? '' : 'none';
  }});
}}

// ── Sorting ───────────────────────────────────────────────
function sortCards() {{
  var key      = document.getElementById('sort-select').value;
  var container = document.getElementById('cards-container');
  var cards    = Array.from(container.querySelectorAll('.candidate-card'));
  cards.sort(function(a, b) {{
    var va = parseFloat(a.dataset[key === 'score' ? 'score' : key]) || 0;
    var vb = parseFloat(b.dataset[key === 'score' ? 'score' : key]) || 0;
    return vb - va;
  }});
  cards.forEach(function(c) {{ container.appendChild(c); }});
}}

// ── Checkbox / Bulk actions ───────────────────────────────
document.addEventListener('change', function(e) {{
  if (e.target.classList.contains('candidate-checkbox')) updateBulkBar();
}});

function updateBulkBar() {{
  var checked = document.querySelectorAll('.candidate-checkbox:checked');
  var bar     = document.getElementById('bulk-bar');
  var count   = document.getElementById('bulk-count');
  if (checked.length > 0) {{
    bar.style.display  = 'flex';
    count.textContent  = checked.length + ' candidate' + (checked.length > 1 ? 's' : '') + ' selected';
  }} else {{
    bar.style.display  = 'none';
  }}
}}

function selectAll() {{
  document.querySelectorAll('.candidate-checkbox').forEach(function(cb) {{
    var card = cb.closest('.candidate-card');
    if (card && card.style.display !== 'none') cb.checked = true;
  }});
  updateBulkBar();
}}

function clearAll() {{
  document.querySelectorAll('.candidate-checkbox').forEach(function(cb) {{ cb.checked = false; }});
  document.getElementById('bulk-bar').style.display = 'none';
}}

function bulkScheduleInterviews() {{
  var checked = document.querySelectorAll('.candidate-checkbox:checked');
  checked.forEach(function(cb, idx) {{
    var name  = cb.dataset.name;
    var email = cb.dataset.email;
    if (email) {{
      // Small delay so browser doesn't block multiple mailto opens
      setTimeout(function() {{ scheduleInterview(name, email); }}, idx * 300);
    }}
  }});
}}

// ── Schedule Interview ────────────────────────────────────
function scheduleInterview(name, email) {{
  if (!email) {{ alert('No email address found for ' + name); return; }}
  var subject = encodeURIComponent('Interview Invitation — ' + name);
  var body    = encodeURIComponent(
    'Dear ' + name + ',\\n\\n' +
    'We would like to invite you for an interview at {company}.\\n\\n' +
    'Please reply with a few times that work for you and we will confirm.\\n\\n' +
    'Looking forward to speaking with you!\\n\\n' +
    'Best regards,\\n{company} Hiring Team'
  );
  window.open('mailto:' + email + '?subject=' + subject + '&body=' + body);
}}
</script>

</body></html>"""

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(html)
    return out_path
