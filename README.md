# SecureClaim — Multi-Document Insurance Claims Adjudication & Fraud Screening System

A full-stack system that reads a complete insurance claim bundle — policy
document, claim form, and every supporting invoice, medical bill, or
damage report — cross-checks every figure against every other document
and against policy terms, and produces a fraud-risk-aware, fully
auditable adjudication decision.

<img width="861" height="395" alt="1" src="https://github.com/user-attachments/assets/b735bff3-def6-4f9b-be4c-f534d402d348" />
<img width="509" height="415" alt="2" src="https://github.com/user-attachments/assets/c48d5357-f347-4d69-a743-132c9272a99b" />
<img width="601" height="418" alt="3" src="https://github.com/user-attachments/assets/8f4bd8c1-e743-4cbf-9332-9244a0f33339" />
<img width="646" height="418" alt="4" src="https://github.com/user-attachments/assets/1a1a0c35-133b-4220-a9c2-573a5cbb6d37" />

## Architecture Diagram

<img width="3000" height="1677" alt="architecture_diagram" src="https://github.com/user-attachments/assets/6c0d650a-aaa3-452d-8618-2d543d66bb1f" />


## Table of Contents

1. [Problem Statement](#1-problem-statement)
2. [Why the Previous Attempts Failed](#2-why-the-previous-attempts-failed)
3. [Solution Overview](#3-solution-overview)
4. [Architecture](#4-architecture)
5. [Key Features](#5-key-features)
6. [Tech Stack](#6-tech-stack)
7. [Challenges Faced & How They Were Solved](#7-challenges-faced--how-they-were-solved)
8. [Project Structure](#8-project-structure)
9. [Getting Started](#9-getting-started)
10. [Worked Example](#10-worked-example)
11. [API Reference](#11-api-reference)
12. [Deliverables Checklist](#12-deliverables-checklist)
13. [Known Limitations & Next Steps](#13-known-limitations--next-steps)

---

## 1. Problem Statement

SecureClaim Insurance Group underwrites auto and property policies for
60,000+ policyholders. Every claim arrives as a bundle of 5–20
documents of mixed quality (clean PDFs, scanned pages, photographed
receipts). A team of 15 adjusters manually reads every document,
cross-references figures against coverage terms, and decides whether to
approve, escalate, or investigate — a process that takes 45–90 minutes
per straightforward claim. At 250–300 claims/week of manual throughput
against 400+ claims/week of incoming volume during storm season, the
backlog grows continuously and legitimate claimants wait longer to be
paid.

The brief: design a system that reads every document in a claim bundle,
cross-checks it against every other document and against the policy,
and produces a fraud-risk-aware adjudication recommendation end-to-end
— without repeating the mistakes of two prior automation attempts that
were shut down after approving batches of inflated claims.

## 2. Why the Previous Attempts Failed

| # | Failure mode | What happened |
|---|---|---|
| 1 | **Monolithic Confusion** | A single agent read the policy, claim form, and every invoice in one pass and mixed up figures between similarly-formatted documents. |
| 2 | **Verification Blind Spot** | The claimed amount was taken at face value instead of being checked against actual invoice line items or policy limits. |
| 3 | **Silent Fabrication** | When a clause was ambiguous or a document was missing, the system filled the gap with a plausible-sounding guess instead of flagging it for a human. |
| 4 | **Uncontained Cascading Errors** | A single OCR misread on one document propagated silently through every downstream step with nothing positioned to catch it. |

Every architectural decision in this project traces back to fixing one
of these four failures **structurally** — as a property of the code,
not as an instruction a model could ignore under pressure.

## 3. Solution Overview

The system is a deterministic, five-stage pipeline orchestrated with
**LangGraph**, sitting behind a **FastAPI** backend and a **React**
frontend, with **MongoDB** as the persistence layer:

```
Ingestion → Structuring → Verification → Fraud Scoring → Routing
```

Each stage is a narrow, single-purpose agent that receives a validated
state object, does one job, and hands off a validated result — never a
single agent trying to "read and decide everything" in one pass. State
is checkpointed to the database after every stage, so a failure at any
point halts the pipeline cleanly instead of letting bad data flow
downstream.

The output for every claim is one of three routing decisions —
`auto_approve`, `manual_review`, or `fraud_investigation` — backed by a
fully cited decision trail: every conclusion the system reaches points
to the exact document and location it came from.

## 4. Architecture

See [`docs/architecture_diagram.svg`](docs/architecture_diagram.svg)
for the full diagram and [`docs/TECHNICAL_WRITEUP.md`](docs/TECHNICAL_WRITEUP.md)
for the complete rationale. Summary:

- **Ingestion** — reads each document in total isolation (per-document
  OCR/parsing), so a figure can never be cross-attributed to the wrong
  document.
- **Structuring** — extracts named fields (amounts, dates, limits) per
  document, gating every field on confidence. Low-confidence fields are
  marked non-verifiable and structurally excluded downstream — never
  guessed.
- **Verification** — actively diffs claimed amounts against invoice
  line items and against the policy's coverage limit. Never trusts a
  number without checking it.
- **Fraud Scoring** — computes a 0–100 score purely from verified
  discrepancies; it has no access to raw documents, so it cannot invent
  a risk factor.
- **Routing** — applies documented thresholds. Any low-confidence
  evidence, missing document, or ambiguous score forces `manual_review`
  rather than an automatic decision.
- **Checkpointing** — every node's output is persisted to MongoDB (or an
  automatic in-memory fallback) immediately. Any exception halts the
  pipeline at that stage and forces `manual_review` — nothing downstream
  ever runs on partial or corrupted state.

## 5. Key Features

- Handles claim bundles of 5–20 mixed-quality documents (clean PDFs,
  scans, plain text) without cross-document confusion
- Detects discrepancies: mismatched amounts, dates, missing documents,
  and claims that exceed coverage limits
- Produces a fraud-risk score (0–100) with an evidence-based, plain-
  language rationale
- Routes every claim into one of three queues automatically
- Full, regulator-ready audit trail — every conclusion cites the exact
  source document and location
- Graceful degradation: a bad scan or unreadable file never fails the
  whole claim bundle
- Cost scales linearly with document count (one model call per
  document, no agentic retry loops)
- Runs fully end-to-end with **zero external infrastructure** — no
  MongoDB instance or LLM API key required for the demo to work

## 6. Tech Stack

| Layer | Technology |
|---|---|
| Orchestration | LangGraph |
| Backend API | FastAPI |
| Data validation | Pydantic |
| Database | MongoDB (pymongo), with automatic in-memory fallback |
| LLM extraction | Groq (optional) with a deterministic heuristic fallback |
| OCR | pdfplumber (clean PDFs), pdf2image + pytesseract (scans) |
| Frontend | React + Vite |
| Containerization | Docker / Docker Compose |

## 7. Challenges Faced & How They Were Solved

**Preventing false positives in field extraction.**
An early version of the heuristic field extractor (used when no LLM API
key is configured) matched money-like patterns too loosely — it picked
up "Section 3" as a coverage limit and "$500 per claim" (a deductible
clause) as a claimed amount, purely from incidental keyword overlap.
Fixed by requiring an explicit phrase ("claimed amount", "coverage
limit") **and** an actual dollar sign on the same line before a field
is ever emitted — conservative by design, since a missed field is safer
than a fabricated one.

**Balancing zero-setup runnability against production realism.**
The brief calls for a working demo that's easy to evaluate, but a real
production system depends on MongoDB and an LLM provider. Both
dependencies were made optional: MongoDB falls back to an in-process
store automatically if unreachable, and the LLM client falls back to
the same regex-based extractor described above if no `GROQ_API_KEY` is
set. The same code path runs in both modes — swapping in real
infrastructure requires zero code changes.

**Designing genuinely explainable fraud scoring, not a black box.**
It would have been simpler to have one model call read a claim and
output a risk score directly — but that reproduces exactly the
"Verification Blind Spot" and "Silent Fabrication" failures from the
brief. Instead, fraud scoring is deliberately dumb: it sums
severity-weighted points from a list of already-verified discrepancy
records and has no access to raw document text at all, so it is
structurally incapable of inventing a risk factor that isn't backed by
real evidence.

**Multipart form-data version incompatibilities.**
During testing, the FastAPI test client returned 422 errors on the
multi-file upload endpoint due to a version mismatch between `fastapi`,
`starlette`, and `python-multipart` (newer `pip install` pulled
incompatible latest versions by default). Resolved by pinning known-
compatible versions in `requirements.txt` after reproducing the issue
in isolation.

**Windows-specific frontend tooling conflicts.**
When running the frontend on Windows, Vite's PostCSS loader climbed the
filesystem and picked up an unrelated `postcss.config.js` at the drive
root (from a different, unrelated project) that referenced Tailwind —
a dependency this project doesn't use. Solved by adding an explicit,
empty `postcss.config.mjs` inside the frontend directory so Vite
resolves its config locally instead of searching upward. This also
surfaced a second issue — Node treats `.js` files as ES modules when
`package.json` declares `"type": "module"`, so the config had to use
`export default` syntax rather than CommonJS `module.exports`.

**Containing cascading errors without over-engineering retries.**
The brief explicitly warns against silent error propagation, but
building a full retry/self-healing agent system was out of scope for a
4-day task and would have reintroduced the cost/complexity problems the
brief also warns against. The chosen middle ground: every pipeline node
is wrapped in a single `try/except` that checkpoints state and halts on
any failure, forcing `manual_review` rather than attempting automatic
recovery. This is simple, auditable, and directly satisfies "uncertain
or low-confidence cases must be routed to a human reviewer."

## 8. Project Structure

```
secureclaim/
├── backend/
│   ├── app/
│   │   ├── agents/          # ingestion, structuring, verification, fraud scoring, routing
│   │   ├── pipeline/        # LangGraph orchestration + checkpointing
│   │   ├── models/          # Pydantic schemas
│   │   ├── routers/         # FastAPI endpoints
│   │   ├── utils/           # OCR, LLM client
│   │   ├── db/               # MongoDB access + in-memory fallback
│   │   └── config.py         # all thresholds, in one auditable place
│   ├── sample_data/          # worked-example claim bundle (planted inconsistency)
│   ├── seed_demo.py          # zero-setup end-to-end demo script
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/       # UploadForm, ClaimsTable, ClaimDetail
│   │   ├── api/               # backend client
│   │   └── App.jsx
│   └── package.json
├── docs/
│   ├── architecture_diagram.svg
│   ├── TECHNICAL_WRITEUP.md
│   └── WORKED_EXAMPLE.md
├── docker-compose.yml
└── README.md
```

## 9. Getting Started

### Fastest option — zero setup

```bash
cd backend
pip install fastapi starlette pydantic langgraph pymongo python-multipart
python seed_demo.py
```

Runs the full pipeline against the sample claim bundle and prints the
fraud score, discrepancies, and complete cited decision trail.

### Full stack

**Backend:**
```bash
cd backend
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend:**
```bash
cd frontend
npm install
npm run dev
```

Open the printed local URL (typically `http://localhost:5173`).

### With Docker

```bash
docker compose up --build
```

Optional environment variables (all have safe fallbacks):

| Variable | Purpose | Default |
|---|---|---|
| `GROQ_API_KEY` | Real LLM extraction instead of the heuristic fallback | unset (heuristic mode) |
| `MONGO_URI` | Persistent storage instead of in-memory fallback | unset (in-memory mode) |

## 10. Worked Example

`backend/sample_data/` contains a 4-document claim bundle with a
**deliberately inserted inconsistency**: a repair invoice inflated to
$6,150 against a claimed amount of $4,800 and an independent damage
assessment of $4,750 — also exceeding the policy's $5,000 coverage
limit. Running it produces:

- **Fraud-risk score: 100/100**
- **Routing: `fraud_investigation`**
- A decision trail citing the exact line in each document responsible
  for every flagged discrepancy

Full walkthrough with real output: [`docs/WORKED_EXAMPLE.md`](docs/WORKED_EXAMPLE.md).

Additional test scenarios covering `auto_approve` and `manual_review`
outcomes (clean claims, missing documents, moderate mismatches, multi-
invoice bundles, coverage-limit breaches) are also included for
independent verification.

## 11. API Reference

| Endpoint | Method | Description |
|---|---|---|
| `/api/claims/submit` | POST | Upload a claim bundle, run the pipeline synchronously |
| `/api/claims/` | GET | List claims, optionally filtered by `?queue=` |
| `/api/claims/{claim_id}` | GET | Full claim state |
| `/api/claims/{claim_id}/decision-trail` | GET | Full cited audit trail |
| `/api/claims/{claim_id}/discrepancies` | GET | Discrepancy records for a claim |
| `/api/health` | GET | Health check + storage mode |

Interactive docs available at `/docs` once the backend is running.

## 12. Deliverables Checklist

- [x] Working demo (`seed_demo.py`, zero setup, plus full frontend/backend)
- [x] Source code (backend + frontend, fully committed)
- [x] Architecture diagram (`docs/architecture_diagram.svg`)
- [x] Technical write-up (`docs/TECHNICAL_WRITEUP.md`)
- [x] Worked example showing a deliberately inserted inconsistency being caught (`docs/WORKED_EXAMPLE.md`)

## 13. Known Limitations & Next Steps

- LLM extraction defaults to a regex heuristic when no API key is
  configured — functional and demonstrably correct on the provided
  samples, but a real key would meaningfully improve robustness on
  messier real-world text.
- No automated test suite is committed; behavior was verified via
  manual and scripted end-to-end runs during development.
- The OCR path (scanned/photographed documents) is implemented and
  wired in but not exercised by the included sample data, which is all
  clean text — a natural next step would be adding a scanned-document
  sample to demonstrate the confidence-degradation path explicitly.
- Next steps for a production version: a proper async task queue for
  large bundles, human-reviewer authentication/roles for the manual
  review queue, and a persisted audit export (PDF/CSV) for regulatory
  submission.
