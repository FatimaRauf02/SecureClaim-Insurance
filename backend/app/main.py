import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.routers import claims
from app.db import mongo

logging.basicConfig(level=logging.INFO)

app = FastAPI(
    title="SecureClaim Adjudication & Fraud Screening API",
    description="Multi-document insurance claims adjudication pipeline "
                "(LangGraph + FastAPI + MongoDB).",
    version="1.0.0",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(claims.router)


@app.get("/api/health")
async def health():
    return {
        "status": "ok",
        "storage_mode": "in_memory_fallback" if mongo.is_using_memory_fallback() else "mongodb",
    }
