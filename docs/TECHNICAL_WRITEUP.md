# SecureClaim — Technical Write-Up
## Multi-Document Insurance Claims Adjudication & Fraud Screening System

## 1. Problem restated

SecureClaim needs a system that reads a full claim bundle (policy PDF,
claim form, 5-20 supporting documents of mixed quality), cross-checks
every figure against every other document and against policy terms, and
produces a fraud-risk-aware, fully auditable routing decision —
`auto_approve`, `manual_review`, or `fraud_investigation` — without
repeating the four documented failures of the two prior automation
attempts.

## 2. Why a straight-line multi-agent pipeline, not one big agent

The single biggest lesson from "Monolithic Confusion" is that a model
reading several similarly-formatted documents in one context window will
cross-attribute figures between them. The fix isn't a smarter prompt —
it's architectural: **never let two documents share a model call before
each has been assigned a doc_id and extracted independently.**

Similarly, "Uncontained Cascading Errors" isn't fixed by asking the model
to "double check its work" — it's fixed by making the pipeline unable to
proceed past a failed stage at all. That's a property of the
orchestration graph, not of any single prompt.

This is why the system is built as a deterministic, five-stage LangGraph
pipeline (ingestion → structuring → verification → fraud scoring →
routing) with a validated Pydantic schema passed between every stage,
rather than a single tool-calling agent loop. It also keeps cost linear:
each stage makes at most one model call per document (or one call total
for verification/scoring, which operate on already-structured data, not
raw text), so cost scales with document count, not with agent
back-and-forth.

## 3. Architecture

See `architecture_diagram.svg` for the full diagram. Summary:

```
Client (React) → FastAPI → LangGraph orchestrator
                              ├─ 1. Ingestion       (per-document OCR/parse)
                              ├─ 2. Structuring     (per-document field extraction)
                              ├─ 3. Verification    (cross-document + policy diffing)
                              ├─ 4. Fraud Scoring    (discrepancy-driven, evidence-only)
                              └─ 5. Routing          (threshold-based, human-in-the-loop)
                              ↓ (checkpoint after every stage)
                            MongoDB (claims / documents / decision_trail / discrepancies)
```

### 3.1 Ingestion agent
Reads each uploaded file **independently**. Clean text/PDF extraction via
`pdfplumber`; scanned pages fall back to OCR (`pdf2image` + `pytesseract`).
A failure on any one document is captured as `ingestion_error` on that
document's record and does **not** raise — the bundle keeps processing.
This directly satisfies "degrade gracefully on malformed, low-quality, or
scanned documents rather than failing the whole claim."

### 3.2 Structuring agent
For each document independently, extracts named fields (`claimed_amount`,
`repair_cost`, `coverage_limit`, `incident_date`, `policy_number`,
`exclusion_clause`, …) via an LLM call (Groq) or, if no API key is
configured, a deterministic regex-based heuristic — both are behind the
same interface in `app/utils/llm_client.py`, so swapping in a real key
requires no other code changes. Every field carries `source_doc_id`,
`source_location`, and `confidence`. Fields below the confidence
threshold (`MIN_FIELD_CONFIDENCE`, default 0.65) are marked
`verifiable=False` and are **structurally excluded** from every
downstream comparison — this is the concrete fix for "Silent
Fabrication": there is no code path that lets an unverified value be
treated as fact.

### 3.3 Verification agent
This is the direct fix for "Verification Blind Spot." It never reads raw
document text — only the confidence-gated `ExtractedField` list — and
actively diffs:
- claimed amount vs. invoice/repair line items (>2% difference flagged;
  >15% is `major`, otherwise `moderate`)
- claimed/repair amount vs. the policy's coverage limit (`critical` if
  exceeded)
- date consistency across all documents (`minor`)
- presence of required document types (policy, claim form, at least one
  supporting invoice/bill/report) — missing ones are `major`
- any unverifiable/low-confidence field becomes its own `moderate`
  discrepancy, so the fraud score and routing decision are always aware
  that a piece of evidence was withheld rather than guessed

Every `DiscrepancyRecord` carries the `field_ids` and `source_doc_ids`
that produced it, and every one generates a `DecisionTrailEntry` citing
`doc_id @ location`.

### 3.4 Fraud scoring agent
Sums severity-weighted points from `state.discrepancies` only (never has
access to raw documents), capped at 100. Because it can only see
discrepancies that verification already tied to real evidence, it cannot
fabricate a risk factor. The rationale text is generated from the same
discrepancy list — again LLM or a templated fallback — so the
explanation is guaranteed to be a restatement of real findings, not an
independent (and potentially hallucinated) narrative.

### 3.5 Routing agent
Applies documented thresholds from `app/config.py`:

| Condition | Decision |
|---|---|
| Any ingestion error, any unverifiable field, or claim-level confidence below floor | `manual_review` |
| Fraud score ≥ 55 | `fraud_investigation` |
| Fraud score ≤ 15 (and all evidence verifiable) | `auto_approve` |
| Everything else (ambiguous band) | `manual_review` |

This is where "uncertain or low-confidence cases must be routed to a
human reviewer rather than resolved automatically" is enforced as code —
not as a prompt instruction the model could ignore.

## 4. Fixing "Uncontained Cascading Errors" specifically

Every node in the LangGraph is wrapped by `_checkpointed()`
(`app/pipeline/graph.py`), which:

1. Runs the stage inside a `try/except`.
2. On success, persists the full state (documents, fields, discrepancies,
   decision trail so far) to MongoDB and advances `state.status`.
3. On **any** exception, sets `status=HALTED`, records
   `halted_at_stage` and `halt_reason`, appends a decision-trail entry
   explaining exactly what happened, persists that, and short-circuits —
   via a conditional edge — straight to a `halted_exit` node that forces
   `routing_decision = manual_review`.

No downstream node ever runs against a partial or corrupt state. A bad
OCR read, a malformed field, or an unexpected exception in any single
stage is contained to that stage and visible in the persisted trail —
it cannot silently reach the final adjudication decision.

## 5. Auditability

Every conclusion the system reaches — from "document ingested" to "final
routing decision" — produces a `DecisionTrailEntry` with a `stage`, a
`statement`, a list of `cites` (human-readable `doc_id @ location`
strings), and a `confidence`. These are queryable per claim via
`GET /api/claims/{id}/decision-trail` and rendered in the frontend's
decision-trail viewer. Nothing in the output layer summarizes or drops
this trail — a regulator can trace every approval or denial back to a
specific line in a specific uploaded document.

## 6. Cost & scale

- Ingestion and structuring make **one model call per document**, not
  per bundle — cost grows linearly with document count.
- Verification and fraud scoring operate on already-structured data
  (fields/discrepancies), not raw text, so they're cheap regardless of
  document length or bundle size.
- The graph is a fixed 5-node pipeline with no agentic loops/retries by
  default, so there's no risk of runaway iteration cost on a hard claim.

## 7. What's stubbed vs. production-ready

- **LLM calls**: wired for Groq (`GROQ_API_KEY` env var) with a
  deterministic heuristic fallback so the system is fully runnable and
  demonstrably correct without any external API key. Swap in a real key
  for production-quality extraction on messier real-world documents.
- **OCR**: uses `pdfplumber` for clean PDFs and falls back to
  `pdf2image` + `pytesseract` for scans; both are real, working
  integrations (not stubs), gated so a missing system dependency (e.g.
  poppler for `pdf2image`) degrades to a low-confidence flag rather than
  a crash.
- **MongoDB**: real `pymongo` integration; falls back to an in-process
  store automatically if no Mongo instance is reachable, so
  `python seed_demo.py` and the test suite run with zero infrastructure.

## 8. Requirement-to-implementation map

| Requirement | Implementation |
|---|---|
| Ingest 5-20 mixed-quality docs | `ingestion_agent.py`, per-file, never fails the bundle |
| No mixing figures between docs | Per-document isolation in ingestion + structuring |
| Cross-check vs. policy + between docs | `verification_agent.py` |
| Fraud-risk score + explanation | `fraud_scoring_agent.py`, evidence-only |
| Route to 3 queues | `routing_agent.py`, documented thresholds |
| Full decision trail, cites doc + location | `DecisionTrailEntry` + `/decision-trail` endpoint + frontend viewer |
| No unbacked coverage determination | Confidence gating on every `ExtractedField` |
| No cascading errors | `_checkpointed()` wrapper + conditional halt routing |
| Graceful degradation on bad scans | `ocr.py` never raises; low confidence flagged, not guessed |
| Linear cost scaling | One call per document; no agentic loops |
