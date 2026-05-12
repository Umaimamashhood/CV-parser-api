"""
llm.py
──────
All AI calls go through here. Uses Groq (free, fast, no credit card).
Model: llama-3.3-70b-versatile

Two functions:
  ask(prompt)       → returns text string
  ask_json(prompt)  → returns Python dict (parsed from AI's JSON response)

If you ever switch AI providers, only change this file.
"""

import json
import time
from groq import Groq
from config import GROQ_API_KEY

_client = Groq(api_key=GROQ_API_KEY)
MODEL   = "llama-3.3-70b-versatile"


def ask(prompt: str, retries: int = 3) -> str:
    """Send a prompt, get back text. Retries on rate limit."""
    for attempt in range(retries):
        try:
            resp = _client.chat.completions.create(
                model       = MODEL,
                messages    = [{"role": "user", "content": prompt}],
                temperature = 0.1,   # low = more consistent output
                max_tokens  = 4096,
            )
            return resp.choices[0].message.content.strip()
        except Exception as e:
            if "rate_limit" in str(e).lower() or "429" in str(e):
                wait = 20 * (attempt + 1)
                print(f"    ⏳ Rate limit — waiting {wait}s...")
                time.sleep(wait)
            else:
                raise
    raise RuntimeError("Groq API failed after retries")


def ask_json(prompt: str) -> dict:
    """
    Send a prompt, get back a Python dict.
    Handles AI wrapping JSON in ```code fences```.
    Never returns None — raises ValueError if no JSON found.
    """
    raw = ask(prompt)

    # Try stripping ```json ... ``` fences
    if "```" in raw:
        for chunk in raw.split("```"):
            cleaned = chunk.strip().lstrip("json").lstrip("JSON").strip()
            if cleaned.startswith("{"):
                try:
                    result = json.loads(cleaned)
                    if isinstance(result, dict):
                        return result
                except Exception:
                    continue

    # Try direct parse
    try:
        result = json.loads(raw)
        if isinstance(result, dict):
            return result
    except Exception:
        pass

    # Last resort: find first { ... } block
    start = raw.find("{")
    end   = raw.rfind("}") + 1
    if start != -1 and end > start:
        try:
            result = json.loads(raw[start:end])
            if isinstance(result, dict):
                return result
        except Exception:
            pass

    raise ValueError(f"No valid JSON in AI response:\n{raw[:300]}")
