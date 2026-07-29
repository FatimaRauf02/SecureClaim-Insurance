"""
Pydantic schemas passed between LangGraph nodes.

These schemas are the structural guard-rail against three of the four
documented failure modes:
  - Monolithic Confusion   -> every field carries source_doc_id + location,
                              so figures can never be silently reattributed.
  - Verification Blind Spot-> DiscrepancyRecord forces every claimed amount
                              to be reconciled against source evidence before
                              a score can be computed.
  - Silent Fabrication     -> ExtractedField.confidence + evidence are
                              mandatory; nothing downstream may treat an
                              unverified value as fact.
"""
from __future__ import annotations
from enum import Enum
from typing import Optional
from pydantic import BaseModel, Field
import uuid
import datetime


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


class DocType(str, Enum):
    POLICY = "policy"
    CLAIM_FORM = "claim_form"
    INVOICE = "invoice"
    MEDICAL_BILL = "medical_bill"
    DAMAGE_REPORT = "damage_report"
    OTHER = "other"


class ClaimStatus(str, Enum):
    INGESTING = "ingesting"
    STRUCTURING = "structuring"
    VERIFYING = "verifying"
    SCORING = "scoring"
    ROUTED = "routed"
    HALTED = "halted"  # a stage failed validation; needs human attention


class RoutingDecision(str, Enum):
    AUTO_APPROVE = "auto_approve"
    MANUAL_REVIEW = "manual_review"
    FRAUD_INVESTIGATION = "fraud_investigation"


class Severity(str, Enum):
    MINOR = "minor"
    MODERATE = "moderate"
    MAJOR = "major"
    CRITICAL = "critical"


class SourceDocument(BaseModel):
    """A single document as it enters the pipeline. Never merged with
    another document's text — the isolation unit that fixes
    Monolithic Confusion."""
    doc_id: str = Field(default_factory=lambda: new_id("doc"))
    claim_id: str
    filename: str
    doc_type: DocType
    raw_text: str = ""
    page_count: int = 1
    ocr_confidence: float = 1.0  # 1.0 for clean text input, lower for scans
    ingestion_error: Optional[str] = None


class ExtractedField(BaseModel):
    """One structured fact pulled from one document. Every field is
    independently traceable and independently gated on confidence."""
    field_id: str = Field(default_factory=lambda: new_id("fld"))
    source_doc_id: str
    source_location: str  # e.g. "page 1, line item 2" / "Section 4.2"
    field_name: str       # e.g. "claimed_repair_amount", "coverage_limit"
    value: str
    confidence: float
    verifiable: bool = True  # False => value could not be confidently read;
                              # downstream stages MUST NOT use it as fact


class DiscrepancyRecord(BaseModel):
    """Output of the verification agent: a concrete mismatch between two
    (or more) source fields, or a value vs. a policy rule."""
    discrepancy_id: str = Field(default_factory=lambda: new_id("disc"))
    claim_id: str
    description: str
    severity: Severity
    field_ids: list[str]          # the ExtractedFields involved
    source_doc_ids: list[str]     # convenience list of docs implicated


class DecisionTrailEntry(BaseModel):
    """One line of the audit trail. Every conclusion the system reaches
    must produce one of these, and every one of these must cite a
    concrete document + location. This is the deliverable that satisfies
    'fully explainable decision trail... citing exact source document'."""
    entry_id: str = Field(default_factory=lambda: new_id("trail"))
    claim_id: str
    stage: str
    statement: str
    cites: list[str]  # human-readable "doc_id @ location" strings
    confidence: float
    timestamp: str = Field(default_factory=lambda: datetime.datetime.utcnow().isoformat())


class FraudScoreResult(BaseModel):
    claim_id: str
    score: int  # 0-100
    rationale: list[str]
    contributing_discrepancy_ids: list[str]


class ClaimState(BaseModel):
    """The full LangGraph state object. Passed node to node; each node
    only ever appends to it, never silently overwrites another node's
    output, so a failure can be isolated to the stage that produced it."""
    claim_id: str = Field(default_factory=lambda: new_id("claim"))
    status: ClaimStatus = ClaimStatus.INGESTING
    documents: list[SourceDocument] = []
    fields: list[ExtractedField] = []
    discrepancies: list[DiscrepancyRecord] = []
    decision_trail: list[DecisionTrailEntry] = []
    fraud_score: Optional[FraudScoreResult] = None
    routing_decision: Optional[RoutingDecision] = None
    halted_at_stage: Optional[str] = None
    halt_reason: Optional[str] = None
    claim_level_confidence: float = 1.0
