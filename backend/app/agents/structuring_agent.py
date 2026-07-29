"""
Structuring Agent
------------------
Job: for each SourceDocument independently, extract named fields
(amounts, dates, coverage limits, exclusions, policy numbers) into
ExtractedField records.

Fixes "Silent Fabrication" structurally: any field the extractor is not
confident about is marked verifiable=False and carries its true
confidence. Downstream agents are required (by contract, and enforced in
verification_agent) to skip non-verifiable fields rather than treat them
as fact.

Still fixes "Monolithic Confusion": called once per document, never once
for the whole bundle -- the LLM/heuristic never sees two documents in the
same call, so it cannot cross-attribute a figure.
"""
from __future__ import annotations
from app.config import MIN_FIELD_CONFIDENCE
from app.models.schemas import ClaimState, ExtractedField, DecisionTrailEntry
from app.utils.llm_client import extract_fields_llm


def run_structuring(state: ClaimState) -> ClaimState:
    for doc in state.documents:
        if doc.ingestion_error or not doc.raw_text.strip():
            continue  # nothing to structure; already flagged at ingestion

        raw_fields = extract_fields_llm(doc.doc_type.value, doc.raw_text)

        for rf in raw_fields:
            confidence = float(rf.get("confidence", 0.5))
            # OCR confidence caps the field confidence -- a perfectly-parsed
            # field from a badly-scanned page still can't be fully trusted.
            effective_confidence = min(confidence, doc.ocr_confidence)
            field = ExtractedField(
                source_doc_id=doc.doc_id,
                source_location=rf.get("source_location", "unknown location"),
                field_name=rf.get("field_name", "unknown_field"),
                value=str(rf.get("value", "")),
                confidence=effective_confidence,
                verifiable=effective_confidence >= MIN_FIELD_CONFIDENCE,
            )
            state.fields.append(field)

        state.decision_trail.append(DecisionTrailEntry(
            claim_id=state.claim_id,
            stage="structuring",
            statement=f"Extracted {len(raw_fields)} field(s) from '{doc.filename}' "
                      f"independently of all other documents in the bundle.",
            cites=[f"{doc.doc_id} @ (whole document)"],
            confidence=doc.ocr_confidence,
        ))

    return state
