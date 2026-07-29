# SecureClaim — Multi-Document Insurance Claims Adjudication & Fraud Screening

Internship Task 3 submission. Full-stack system: React frontend, FastAPI
+ LangGraph backend, MongoDB (with automatic in-memory fallback).

## Deliverables in this folder

- `backend/` — full source code (FastAPI + LangGraph pipeline)
- `frontend/` — full source code (React + Vite)
- `docs/architecture_diagram.svg` — architecture diagram
- `docs/TECHNICAL_WRITEUP.md` — technical write-up
- `docs/WORKED_EXAMPLE.md` — worked example showing a deliberately
  inserted document inconsistency being caught, with real pipeline output
- `backend/sample_data/` — the 4-document sample bundle used in the
  worked example
- `backend/seed_demo.py` — runs the worked example with **zero setup**
  (no Mongo, no API key required)

## Fastest way to see it work (no infra needed)

```bash
cd backend
pip install fastapi starlette pydantic langgraph pymongo python-multipart
python seed_demo.py
```

This runs the full pipeline against `sample_data/` and prints the
decision trail, discrepancies, fraud score, and routing decision to the
console (also written to `backend/worked_example_output.json`).

## Running the full stack

### Backend

```bash
cd backend
pip install -r requirements.txt
# Optional: for OCR on scanned docs, install system deps: poppler-utils, tesseract-ocr
# Optional: export GROQ_API_KEY=... for real LLM extraction (heuristic fallback works without it)
# Optional: export MONGO_URI=mongodb://localhost:27017 (falls back to in-memory automatically)
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`. The dev server proxies `/api` to
`http://localhost:8000` (see `vite.config.js`).

### With Docker Compose

```bash
docker compose up --build
```

Starts MongoDB, the backend on port 8000, and the frontend on port 5173.

## Using the app

1. **Submit claim** tab — add the policy, claim form, and every
   supporting document (invoices, medical bills, damage reports). Doc
   type is auto-guessed from the filename and editable per file.
2. Submitting runs the full pipeline synchronously and takes you to the
   claim's decision trail.
3. **All claims / Auto-approved / Manual review / Fraud investigation**
   tabs — browse the relevant queue; click any row to open its full,
   cited decision trail and discrepancy list.

Try it with `backend/sample_data/` (policy.txt, claim_form.txt,
invoice.txt, damage_report.txt) to see the planted inconsistency get
caught — see `docs/WORKED_EXAMPLE.md` for exactly what to expect.

## Design notes

See `docs/TECHNICAL_WRITEUP.md` for the full architecture rationale,
including how each of SecureClaim's four documented failure modes
(Monolithic Confusion, Verification Blind Spot, Silent Fabrication,
Uncontained Cascading Errors) is fixed structurally rather than by
prompting alone.
