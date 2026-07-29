"""
Ingestion Agent
----------------
Job: turn raw uploaded files into isolated SourceDocument objects.

Fixes "Monolithic Confusion": each document is read and OCR'd completely
independently. Nothing here ever concatenates two documents' text before
a doc_id has been assigned, so a figure can never be silently reattributed
to the wrong document later in the pipeline.

Fixes half of "Uncontained Cascading Errors": a failure reading one file
is captured on that SourceDocument (ingestion_error) and does not raise,
so the bundle keeps processing. The orchestrator decides what to do with
a failed document (routing_agent forces manual_review if any document in
the bundle failed or came in low-confidence).
"""
from __future__ import annotations
import logging
from app.models.schemas import ClaimState, SourceDocument, DocType, DecisionTrailEntry
from app.utils.ocr import extract_text_and_confidence

logger = logging.getLogger("secureclaim.agents.ingestion")


def run_ingestion(state: ClaimState, uploaded_files: list[dict]) -> ClaimState:
    """uploaded_files: list of {filename, file_path, doc_type}"""
    for f in uploaded_files:
        text, confidence, pages, error = extract_text_and_confidence(f["file_path"])
        doc = SourceDocument(
            claim_id=state.claim_id,
            filename=f["filename"],
            doc_type=DocType(f.get("doc_type", DocType.OTHER)),
            raw_text=text,
            page_count=pages,
            ocr_confidence=confidence,
            ingestion_error=error,
        )
        state.documents.append(doc)

        if error:
            state.decision_trail.append(DecisionTrailEntry(
                claim_id=state.claim_id,
                stage="ingestion",
                statement=f"Document '{f['filename']}' could not be fully read ({error}). "
                          f"Flagged low-confidence rather than guessed.",
                cites=[f"{doc.doc_id} @ (whole document)"],
                confidence=confidence,
            ))
        else:
            state.decision_trail.append(DecisionTrailEntry(
                claim_id=state.claim_id,
                stage="ingestion",
                statement=f"Document '{f['filename']}' ({doc.doc_type.value}) ingested "
                          f"in isolation, {pages} page(s), confidence {confidence:.2f}.",
                cites=[f"{doc.doc_id} @ (whole document)"],
                confidence=confidence,
            ))

        logger.info("Ingested %s as %s (confidence=%.2f)", f["filename"], doc.doc_id, confidence)

    return state
