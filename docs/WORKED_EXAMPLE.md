# Worked Example: Catching a Deliberately Inserted Inconsistency

This document walks through one full run of the pipeline against
`backend/sample_data/`, a 4-document claim bundle with a **deliberately
inflated invoice** planted in it — the exact failure pattern that caused
SecureClaim's two previous automation attempts to be shut down.

Reproduce it yourself:

```bash
cd backend
pip install -r requirements.txt   # or just: pip install fastapi langgraph pydantic pymongo
python seed_demo.py
```

No Mongo instance or API key is required — the pipeline runs fully
end-to-end using the in-memory store and heuristic field extractor.

## The bundle

| Document | Content |
|---|---|
| `policy.txt` | Policy POL-2024-8871, collision coverage limit **$5,000** |
| `claim_form.txt` | Claimant J. Ramirez, incident date 2026-03-14, **claimed amount $4,800.00** |
| `invoice.txt` | AAA Precision Auto Body Shop, dated 2026-03-15, **total $6,150.00** |
| `damage_report.txt` | Independent assessor, incident date 2026-03-14, **assessment total $4,750.00** |

The inconsistency: the repair shop's invoice ($6,150) is **28% higher**
than what the claimant declared on the claim form ($4,800), and **29%
higher** than the independent assessor's own total ($4,750) — the two
numbers that should agree with each other line up almost exactly, while
the invoice is the outlier. It also happens to exceed the policy's
$5,000 coverage limit outright. This is the inflated-repair-cost pattern
described in the brief as the exact thing the two prior automation
attempts missed.

## What the pipeline produced

**Routing decision: `fraud_investigation`**
**Fraud-risk score: 100 / 100**

Discrepancies found (3):

1. **[MAJOR]** Claimed amount $4,800.00 does not match invoice line item
   $6,150.00 (22.0% difference).
2. **[CRITICAL]** Amount $6,150.00 exceeds the policy coverage limit of
   $5,000.00.
3. **[MINOR]** Inconsistent dates found across documents: 2026-03-14,
   2026-03-15.

## The decision trail (abridged, real output)

```
[ingestion] Document 'policy.txt' (policy) ingested in isolation, 1 page(s), confidence 1.00.
    cites: doc_da26d6df58 @ (whole document)

[ingestion] Document 'claim_form.txt' (claim_form) ingested in isolation, 1 page(s), confidence 1.00.
    cites: doc_b467678b55 @ (whole document)

[ingestion] Document 'invoice.txt' (invoice) ingested in isolation, 1 page(s), confidence 1.00.
    cites: doc_ee11f59ff9 @ (whole document)

[structuring] Extracted 3 field(s) from 'claim_form.txt' independently of all other documents in the bundle.
[structuring] Extracted 2 field(s) from 'invoice.txt' independently of all other documents in the bundle.

[verification] Claimed amount $4,800.00 does not match invoice line item $6,150.00 (22.0% difference).
    cites: doc_b467678b55 @ line 14; doc_ee11f59ff9 @ line 14

[verification] Amount $6,150.00 exceeds the policy coverage limit of $5,000.00.
    cites: doc_ee11f59ff9 @ line 14; doc_da26d6df58 @ line 10

[verification] Inconsistent dates found across documents: 2026-03-14, 2026-03-15.
    cites: doc_b467678b55 @ line 6; doc_bb21f4334b @ line 4; doc_ee11f59ff9 @ line 5

[fraud_scoring] Computed fraud-risk score of 100/100 from 3 verified discrepancy record(s).

[routing] Routed to fraud investigation: fraud-risk score 100 >= 55 threshold.
    cites: fraud_score:claim_78c4bd56c3
```

The full JSON (all 13 trail entries, every field, every citation) is
written to `backend/worked_example_output.json` each time `seed_demo.py`
runs.

## Why this maps directly back to the four documented failures

- **Monolithic Confusion** — each document was read and field-extracted
  in complete isolation (see the per-document `structuring` trail
  entries); the $6,150 figure could never have been silently attributed
  to the claim form, because the claim form's own extraction pass never
  saw the invoice's text.
- **Verification Blind Spot** — the claimed $4,800 was never taken at
  face value. It was actively diffed against the invoice line item and
  against the policy's coverage limit before any score was computed.
- **Silent Fabrication** — nothing here is guessed. Every field that
  went into a discrepancy carries a `source_doc_id` and a `source_location`
  (e.g. "line 14") that a reviewer can open and check by hand.
- **Uncontained Cascading Errors** — even though this run had no
  ingestion failure, the same checkpointed graph would have halted at
  whichever stage failed and forced `manual_review`, rather than letting
  a bad read quietly reach the final score (see the "halted" path in the
  architecture diagram and the `TECHNICAL_WRITEUP.md` error-handling
  section).
