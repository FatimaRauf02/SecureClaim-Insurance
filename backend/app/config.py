"""
Central configuration for SecureClaim adjudication backend.

All thresholds live here so routing behaviour can be tuned/audited
without touching agent logic (a regulatory reviewer should be able
to see exactly what triggers each routing decision).
"""
import os

# --- LLM configuration -------------------------------------------------
# The pipeline is LLM-agnostic behind app/utils/llm_client.py. Set GROQ_API_KEY
# to use a real model for structuring / explanation generation. If no key is
# present the client falls back to a deterministic heuristic mode so the
# whole pipeline still runs end-to-end for grading/demo purposes.
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-70b-versatile")

# --- Mongo configuration -------------------------------------------------
# If Mongo isn't reachable, db/mongo.py transparently falls back to an
# in-process store so `python seed_demo.py` works with zero infra.
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB_NAME = os.getenv("MONGO_DB_NAME", "secureclaim")

# --- Confidence / routing thresholds -------------------------------------
# Any extracted field below this confidence is treated as "unverifiable"
# rather than guessed. This is the structural fix for "Silent Fabrication".
MIN_FIELD_CONFIDENCE = 0.65

# Discrepancy severity -> points added to the fraud-risk score (0-100 scale)
DISCREPANCY_SEVERITY_WEIGHTS = {
    "minor": 8,       # e.g. date off by a couple of days, formatting mismatch
    "moderate": 20,    # e.g. amount mismatch under 15%
    "major": 40,       # e.g. amount mismatch over 15%, missing required doc
    "critical": 60,    # e.g. claimed amount exceeds policy coverage limit
}

# Routing thresholds on the final fraud-risk score (0-100)
FRAUD_SCORE_AUTO_APPROVE_MAX = 15      # score <= this AND no missing docs/low-confidence fields
FRAUD_SCORE_FRAUD_QUEUE_MIN = 55       # score >= this -> fraud investigation queue
# everything in between (or any low-confidence/missing-evidence case) -> manual_review

# Any document whose OCR/extraction confidence falls below this forces
# manual_review regardless of fraud score (constraint: uncertain cases
# must never be auto-resolved).
MIN_CLAIM_LEVEL_CONFIDENCE_FOR_AUTO = 0.75
