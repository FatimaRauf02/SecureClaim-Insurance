"""
Verification / Cross-Reference Agent
--------------------------------------
Job: this is the direct fix for "Verification Blind Spot". It NEVER takes
a claimed amount at face value. It pulls the verifiable (confidence-gated)
fields produced by structuring_agent and actively diffs them:
  - claimed amount (claim form) vs invoice/repair line items
  - claimed/repair amount vs the policy's coverage limit
  - incident date consistency across claim form, invoices, damage reports
  - presence of required supporting documents

Every discrepancy found is backed by field_ids that trace straight back
to source_doc_id + source_location, which is what makes the final
decision trail auditable.

Non-verifiable fields (confidence below threshold) are explicitly
excluded from comparison and instead surface as a discrepancy of their
own ("insufficient evidence"), which is what forces manual_review instead
of letting the routing agent guess.
"""
from __future__ import annotations
from app.models.schemas import (
    ClaimState, DiscrepancyRecord, Severity, DecisionTrailEntry, DocType,
)


def _parse_amount(value: str) -> float | None:
    try:
        return float(str(value).replace(",", "").replace("$", "").strip())
    except (ValueError, TypeError):
        return None


def run_verification(state: ClaimState) -> ClaimState:
    verifiable = [f for f in state.fields if f.verifiable]
    unverifiable = [f for f in state.fields if not f.verifiable]

    doc_by_id = {d.doc_id: d for d in state.documents}

    claimed_fields = [f for f in verifiable if f.field_name in ("claimed_amount",)]
    cost_fields = [f for f in verifiable if f.field_name in ("repair_cost", "total_amount")]
    limit_fields = [f for f in verifiable if f.field_name == "coverage_limit"]
    date_fields = [f for f in verifiable if f.field_name in ("incident_date", "date")]

    # 1) Claimed amount vs actual invoice/report line items -------------
    for cf in claimed_fields:
        claimed_val = _parse_amount(cf.value)
        if claimed_val is None:
            continue
        for costf in cost_fields:
            cost_val = _parse_amount(costf.value)
            if cost_val is None or costf.source_doc_id == cf.source_doc_id:
                continue
            if cost_val <= 0:
                continue
            pct_diff = abs(claimed_val - cost_val) / cost_val
            if pct_diff > 0.02:  # >2% difference is worth flagging
                severity = Severity.MAJOR if pct_diff > 0.15 else Severity.MODERATE
                disc = DiscrepancyRecord(
                    claim_id=state.claim_id,
                    description=(
                        f"Claimed amount ${claimed_val:,.2f} does not match invoice "
                        f"line item ${cost_val:,.2f} ({pct_diff*100:.1f}% difference)."
                    ),
                    severity=severity,
                    field_ids=[cf.field_id, costf.field_id],
                    source_doc_ids=[cf.source_doc_id, costf.source_doc_id],
                )
                state.discrepancies.append(disc)
                state.decision_trail.append(DecisionTrailEntry(
                    claim_id=state.claim_id,
                    stage="verification",
                    statement=disc.description,
                    cites=[
                        f"{cf.source_doc_id} @ {cf.source_location}",
                        f"{costf.source_doc_id} @ {costf.source_location}",
                    ],
                    confidence=min(cf.confidence, costf.confidence),
                ))

    # 2) Claimed/repair amount vs policy coverage limit ------------------
    for amt_field in claimed_fields + cost_fields:
        amt_val = _parse_amount(amt_field.value)
        if amt_val is None:
            continue
        for lf in limit_fields:
            limit_val = _parse_amount(lf.value)
            if limit_val is None:
                continue
            if amt_val > limit_val:
                disc = DiscrepancyRecord(
                    claim_id=state.claim_id,
                    description=(
                        f"Amount ${amt_val:,.2f} exceeds the policy coverage limit "
                        f"of ${limit_val:,.2f}."
                    ),
                    severity=Severity.CRITICAL,
                    field_ids=[amt_field.field_id, lf.field_id],
                    source_doc_ids=[amt_field.source_doc_id, lf.source_doc_id],
                )
                state.discrepancies.append(disc)
                state.decision_trail.append(DecisionTrailEntry(
                    claim_id=state.claim_id,
                    stage="verification",
                    statement=disc.description,
                    cites=[
                        f"{amt_field.source_doc_id} @ {amt_field.source_location}",
                        f"{lf.source_doc_id} @ {lf.source_location}",
                    ],
                    confidence=min(amt_field.confidence, lf.confidence),
                ))

    # 3) Date consistency across documents --------------------------------
    seen_dates = {}
    for df in date_fields:
        seen_dates.setdefault(df.value, []).append(df)
    if len(seen_dates) > 1:
        all_involved = [f for group in seen_dates.values() for f in group]
        disc = DiscrepancyRecord(
            claim_id=state.claim_id,
            description=(
                f"Inconsistent dates found across documents: "
                f"{', '.join(sorted(seen_dates.keys()))}."
            ),
            severity=Severity.MINOR,
            field_ids=[f.field_id for f in all_involved],
            source_doc_ids=list({f.source_doc_id for f in all_involved}),
        )
        state.discrepancies.append(disc)
        state.decision_trail.append(DecisionTrailEntry(
            claim_id=state.claim_id,
            stage="verification",
            statement=disc.description,
            cites=[f"{f.source_doc_id} @ {f.source_location}" for f in all_involved],
            confidence=min(f.confidence for f in all_involved),
        ))

    # 4) Missing required documents ---------------------------------------
    present_types = {d.doc_type for d in state.documents if not d.ingestion_error}
    if DocType.POLICY not in present_types:
        state.discrepancies.append(_missing_doc_discrepancy(state.claim_id, "policy document"))
    if DocType.CLAIM_FORM not in present_types:
        state.discrepancies.append(_missing_doc_discrepancy(state.claim_id, "claim form"))
    has_supporting_evidence = bool(
        {DocType.INVOICE, DocType.MEDICAL_BILL, DocType.DAMAGE_REPORT} & present_types
    )
    if not has_supporting_evidence:
        state.discrepancies.append(_missing_doc_discrepancy(
            state.claim_id, "supporting invoice/medical bill/damage report"))

    # 5) Unverifiable (low-confidence) fields become their own discrepancy
    for uf in unverifiable:
        doc = doc_by_id.get(uf.source_doc_id)
        disc = DiscrepancyRecord(
            claim_id=state.claim_id,
            description=(
                f"Field '{uf.field_name}' from '{doc.filename if doc else uf.source_doc_id}' "
                f"could not be extracted with sufficient confidence "
                f"({uf.confidence:.2f}) and was NOT used in verification."
            ),
            severity=Severity.MODERATE,
            field_ids=[uf.field_id],
            source_doc_ids=[uf.source_doc_id],
        )
        state.discrepancies.append(disc)
        state.decision_trail.append(DecisionTrailEntry(
            claim_id=state.claim_id,
            stage="verification",
            statement=disc.description,
            cites=[f"{uf.source_doc_id} @ {uf.source_location}"],
            confidence=uf.confidence,
        ))

    return state


def _missing_doc_discrepancy(claim_id: str, doc_desc: str) -> DiscrepancyRecord:
    return DiscrepancyRecord(
        claim_id=claim_id,
        description=f"Required document missing from bundle: {doc_desc}.",
        severity=Severity.MAJOR,
        field_ids=[],
        source_doc_ids=[],
    )
