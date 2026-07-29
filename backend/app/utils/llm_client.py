"""
LLM client abstraction.

The pipeline calls this module for two things only:
  1. structuring: pull named fields out of a document's raw text
  2. explanation: turn a list of discrepancies into a short, readable
     fraud-risk rationale

Both are deliberately narrow, single-purpose calls (never "read the whole
bundle and decide everything"), which is the direct fix for the
"Monolithic Confusion" failure mode.

If GROQ_API_KEY is set, real calls are made to Groq's OpenAI-compatible
endpoint. If not, a deterministic regex/heuristic fallback is used so the
full pipeline still runs for grading/demo purposes without requiring any
API key. Swap in a real key any time; no other code changes needed.
"""
from __future__ import annotations
import json
import logging
import re
from app.config import GROQ_API_KEY, GROQ_MODEL

logger = logging.getLogger("secureclaim.llm")

_USE_REAL_LLM = bool(GROQ_API_KEY)

if _USE_REAL_LLM:
    try:
        from groq import Groq
        _client = Groq(api_key=GROQ_API_KEY)
    except Exception as e:  # noqa: BLE001
        logger.warning("Groq client unavailable (%s); using heuristic fallback.", e)
        _USE_REAL_LLM = False


FIELD_EXTRACTION_PROMPT = """You extract structured facts from ONE insurance
document at a time. Never invent a value. If a fact is not clearly present,
omit it rather than guessing. Return strict JSON: a list of objects with
keys: field_name, value, source_location, confidence (0-1).

Document type: {doc_type}
Document text:
---
{text}
---
Return ONLY the JSON list, nothing else."""


def extract_fields_llm(doc_type: str, text: str) -> list[dict]:
    if _USE_REAL_LLM:
        try:
            resp = _client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": FIELD_EXTRACTION_PROMPT.format(
                    doc_type=doc_type, text=text[:6000])}],
                temperature=0,
            )
            content = resp.choices[0].message.content.strip()
            content = re.sub(r"^```json|```$", "", content).strip()
            return json.loads(content)
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM extraction failed (%s); falling back to heuristics.", e)
    return _heuristic_extract_fields(doc_type, text)


def _heuristic_extract_fields(doc_type: str, text: str) -> list[dict]:
    """Deterministic regex-based extraction used when no LLM key is
    configured. Deliberately conservative: a field is only emitted when a
    specific, unambiguous phrase AND an actual dollar figure are both
    present on the line, otherwise it's left out (never guessed). This
    avoids treating incidental words (e.g. 'per claim' in a deductible
    clause, or a 'Section 3' heading) as a monetary field."""
    fields = []
    lines = text.splitlines()

    money_pattern = re.compile(r"\$\s?([0-9]{1,3}(?:,[0-9]{3})*(?:\.[0-9]{2})?)")
    date_pattern = re.compile(r"\b(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}/\d{4})\b")

    for i, line in enumerate(lines):
        loc = f"line {i+1}"
        lower = line.lower()
        m = money_pattern.search(line)

        if m:
            if "claimed amount" in lower or "claim amount" in lower:
                fields.append({
                    "field_name": "claimed_amount", "value": m.group(1).replace(",", ""),
                    "source_location": loc, "confidence": 0.9,
                })
            elif "coverage limit" in lower or "policy limit" in lower:
                fields.append({
                    "field_name": "coverage_limit", "value": m.group(1).replace(",", ""),
                    "source_location": loc, "confidence": 0.9,
                })
            elif "repair cost" in lower or "repair estimate" in lower:
                fields.append({
                    "field_name": "repair_cost", "value": m.group(1).replace(",", ""),
                    "source_location": loc, "confidence": 0.9,
                })
            elif "total amount" in lower or "assessment total" in lower or lower.strip().startswith("total"):
                fields.append({
                    "field_name": "total_amount", "value": m.group(1).replace(",", ""),
                    "source_location": loc, "confidence": 0.9,
                })

        if "incident date" in lower:
            dm = date_pattern.search(line)
            if dm:
                fields.append({
                    "field_name": "incident_date", "value": dm.group(1),
                    "source_location": loc, "confidence": 0.9,
                })
        elif lower.strip().startswith("date"):
            dm = date_pattern.search(line)
            if dm:
                fields.append({
                    "field_name": "date", "value": dm.group(1),
                    "source_location": loc, "confidence": 0.9,
                })

        if "exclusion:" in lower or lower.strip().startswith("exclusion"):
            fields.append({
                "field_name": "exclusion_clause", "value": line.strip(),
                "source_location": loc, "confidence": 0.75,
            })

        if "policy number" in lower or "policy #" in lower:
            pm = re.search(r"[A-Z]{2,}-[0-9\-]{3,}", line)
            if pm:
                fields.append({
                    "field_name": "policy_number", "value": pm.group(0),
                    "source_location": loc, "confidence": 0.95,
                })

    return fields


EXPLANATION_PROMPT = """You are writing a fraud-risk rationale for an
insurance adjuster. You will be given a list of concrete discrepancies
that were found (already verified against source documents). Summarize
them into 2-4 short, plain-language bullet points. Do NOT introduce any
fact not present in the list. Do NOT soften or omit a discrepancy.

Discrepancies:
{discrepancies}

Return ONLY the bullet points, one per line, no preamble."""


def explain_discrepancies_llm(discrepancies: list[dict]) -> list[str]:
    if not discrepancies:
        return ["No discrepancies were found across the submitted documents."]
    if _USE_REAL_LLM:
        try:
            resp = _client.chat.completions.create(
                model=GROQ_MODEL,
                messages=[{"role": "user", "content": EXPLANATION_PROMPT.format(
                    discrepancies=json.dumps(discrepancies, indent=2))}],
                temperature=0,
            )
            content = resp.choices[0].message.content.strip()
            return [l.strip("-• ").strip() for l in content.splitlines() if l.strip()]
        except Exception as e:  # noqa: BLE001
            logger.warning("LLM explanation failed (%s); falling back to templated text.", e)
    return [f"[{d['severity'].upper()}] {d['description']}" for d in discrepancies]
