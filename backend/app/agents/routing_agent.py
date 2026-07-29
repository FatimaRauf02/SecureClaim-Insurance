"""
Routing Agent
--------------
Job: apply the auditable, documented thresholds from app/config.py to
decide auto_approve / manual_review / fraud_investigation.

This is where "Uncertain or low-confidence cases must be routed to a
human reviewer rather than resolved automatically" is enforced as code,
not just as a prompt instruction:
  - any ingestion error on any document        -> manual_review
  - any unverifiable (low-confidence) field     -> manual_review
  - claim-level confidence below threshold      -> manual_review
  - fraud score in the low band + all evidence
    verifiable                                  -> auto_approve
  - fraud score in the high band                -> fraud_investigation
  - everything else                             -> manual_review
"""
from __future__ import annotations
from app.config import (
    FRAUD_SCORE_AUTO_APPROVE_MAX, FRAUD_SCORE_FRAUD_QUEUE_MIN,
    MIN_CLAIM_LEVEL_CONFIDENCE_FOR_AUTO,
)
from app.models.schemas import ClaimState, RoutingDecision, ClaimStatus, DecisionTrailEntry


def run_routing(state: ClaimState) -> ClaimState:
    has_ingestion_errors = any(d.ingestion_error for d in state.documents)
    has_unverifiable_fields = any(not f.verifiable for f in state.fields)

    # claim-level confidence = weakest link across all documents
    if state.documents:
        state.claim_level_confidence = min(d.ocr_confidence for d in state.documents)
    else:
        state.claim_level_confidence = 0.0

    score = state.fraud_score.score if state.fraud_score else 100

    if has_ingestion_errors or has_unverifiable_fields or \
       state.claim_level_confidence < MIN_CLAIM_LEVEL_CONFIDENCE_FOR_AUTO:
        decision = RoutingDecision.MANUAL_REVIEW
        reason = (
            "Routed to manual review: unresolved low-confidence evidence or "
            "an ingestion error is present, so the system will not auto-decide."
        )
    elif score >= FRAUD_SCORE_FRAUD_QUEUE_MIN:
        decision = RoutingDecision.FRAUD_INVESTIGATION
        reason = f"Routed to fraud investigation: fraud-risk score {score} >= {FRAUD_SCORE_FRAUD_QUEUE_MIN} threshold."
    elif score <= FRAUD_SCORE_AUTO_APPROVE_MAX:
        decision = RoutingDecision.AUTO_APPROVE
        reason = f"Auto-approved: fraud-risk score {score} <= {FRAUD_SCORE_AUTO_APPROVE_MAX} threshold, all evidence verifiable."
    else:
        decision = RoutingDecision.MANUAL_REVIEW
        reason = f"Routed to manual review: fraud-risk score {score} falls in the ambiguous band."

    state.routing_decision = decision
    state.status = ClaimStatus.ROUTED

    state.decision_trail.append(DecisionTrailEntry(
        claim_id=state.claim_id,
        stage="routing",
        statement=reason,
        cites=[f"fraud_score:{state.fraud_score.claim_id}"] if state.fraud_score else [],
        confidence=state.claim_level_confidence,
    ))

    return state
