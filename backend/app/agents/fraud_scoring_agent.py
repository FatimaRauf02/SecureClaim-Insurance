"""
Fraud Scoring Agent
--------------------
Job: turn the verified discrepancy list (never raw documents -- it has no
access to raw_text at all) into a bounded 0-100 fraud-risk score plus a
plain-language, evidence-cited rationale.

Because this agent only ever sees DiscrepancyRecord objects (which
already carry field_ids/source_doc_ids back to real evidence), it
structurally cannot fabricate a risk factor that isn't backed by
something verification_agent actually found.
"""
from __future__ import annotations
from app.config import DISCREPANCY_SEVERITY_WEIGHTS
from app.models.schemas import ClaimState, FraudScoreResult, DecisionTrailEntry
from app.utils.llm_client import explain_discrepancies_llm


def run_fraud_scoring(state: ClaimState) -> ClaimState:
    score = 0
    for d in state.discrepancies:
        score += DISCREPANCY_SEVERITY_WEIGHTS.get(d.severity.value, 10)
    score = min(score, 100)

    rationale = explain_discrepancies_llm([
        {"description": d.description, "severity": d.severity.value}
        for d in state.discrepancies
    ])

    result = FraudScoreResult(
        claim_id=state.claim_id,
        score=score,
        rationale=rationale,
        contributing_discrepancy_ids=[d.discrepancy_id for d in state.discrepancies],
    )
    state.fraud_score = result

    state.decision_trail.append(DecisionTrailEntry(
        claim_id=state.claim_id,
        stage="fraud_scoring",
        statement=f"Computed fraud-risk score of {score}/100 from "
                  f"{len(state.discrepancies)} verified discrepancy record(s).",
        cites=[f"discrepancy:{d.discrepancy_id}" for d in state.discrepancies],
        confidence=1.0,
    ))

    return state
