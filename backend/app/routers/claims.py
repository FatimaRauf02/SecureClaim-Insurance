from __future__ import annotations
import os
import shutil
import uuid
from fastapi import APIRouter, UploadFile, File, Form, HTTPException
from typing import List

from app.pipeline.graph import run_pipeline_for_claim
from app.models.schemas import ClaimState, DocType
from app.db import mongo

router = APIRouter(prefix="/api/claims", tags=["claims"])

UPLOAD_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "_uploads")
os.makedirs(UPLOAD_DIR, exist_ok=True)


@router.post("/submit")
async def submit_claim(
    files: List[UploadFile] = File(...),
    doc_types: List[str] = Form(...),
):
    """Upload a full claim bundle. doc_types must be a parallel list to
    files, one DocType value per file (policy / claim_form / invoice /
    medical_bill / damage_report / other)."""
    if len(files) != len(doc_types):
        raise HTTPException(400, "files and doc_types must be the same length")

    claim_dir = os.path.join(UPLOAD_DIR, uuid.uuid4().hex[:10])
    os.makedirs(claim_dir, exist_ok=True)

    uploaded = []
    for f, dt in zip(files, doc_types):
        if dt not in [d.value for d in DocType]:
            dt = DocType.OTHER.value
        dest = os.path.join(claim_dir, f.filename)
        with open(dest, "wb") as out:
            shutil.copyfileobj(f.file, out)
        uploaded.append({"filename": f.filename, "file_path": dest, "doc_type": dt})

    final_state: ClaimState = run_pipeline_for_claim(uploaded)
    return final_state.model_dump(mode="json")


@router.get("/{claim_id}")
async def get_claim(claim_id: str):
    claim = mongo.find_one("claims", "claim_id", claim_id)
    if not claim:
        raise HTTPException(404, "Claim not found")
    return claim


@router.get("/{claim_id}/decision-trail")
async def get_decision_trail(claim_id: str):
    return mongo.find_many("decision_trail", "claim_id", claim_id)


@router.get("/{claim_id}/discrepancies")
async def get_discrepancies(claim_id: str):
    return mongo.find_many("discrepancies", "claim_id", claim_id)


@router.get("/")
async def list_claims(queue: str | None = None):
    claims = mongo.find_all("claims")
    if queue:
        claims = [c for c in claims if c.get("routing_decision") == queue]
    return claims
