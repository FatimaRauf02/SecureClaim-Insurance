"""
Runs the full adjudication pipeline directly (no server, no Mongo needed --
falls back to in-memory store automatically) against the sample claim
bundle in sample_data/, which contains a DELIBERATELY INSERTED
inconsistency: the repair invoice total ($6,150) doesn't match either the
claim form's claimed amount ($4,800) or the independent damage assessor's
total ($4,750), and it also exceeds the policy's $5,000 coverage limit.

Usage:
    cd backend
    pip install -r requirements.txt
    python seed_demo.py
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(__file__))

from app.pipeline.graph import run_pipeline_for_claim  # noqa: E402
from app.models.schemas import DocType  # noqa: E402

SAMPLE_DIR = os.path.join(os.path.dirname(__file__), "sample_data")


def main():
    uploaded_files = [
        {"filename": "policy.txt", "file_path": os.path.join(SAMPLE_DIR, "policy.txt"), "doc_type": DocType.POLICY.value},
        {"filename": "claim_form.txt", "file_path": os.path.join(SAMPLE_DIR, "claim_form.txt"), "doc_type": DocType.CLAIM_FORM.value},
        {"filename": "invoice.txt", "file_path": os.path.join(SAMPLE_DIR, "invoice.txt"), "doc_type": DocType.INVOICE.value},
        {"filename": "damage_report.txt", "file_path": os.path.join(SAMPLE_DIR, "damage_report.txt"), "doc_type": DocType.DAMAGE_REPORT.value},
    ]

    print("=" * 70)
    print("SECURECLAIM — running adjudication pipeline on worked example")
    print("=" * 70)

    final_state = run_pipeline_for_claim(uploaded_files)

    print(f"\nClaim ID: {final_state.claim_id}")
    print(f"Final status: {final_state.status.value}")
    print(f"Routing decision: {final_state.routing_decision.value if final_state.routing_decision else 'N/A'}")

    if final_state.fraud_score:
        print(f"\nFraud-risk score: {final_state.fraud_score.score}/100")
        print("Rationale:")
        for line in final_state.fraud_score.rationale:
            print(f"  - {line}")

    print(f"\nDiscrepancies found ({len(final_state.discrepancies)}):")
    for d in final_state.discrepancies:
        print(f"  [{d.severity.value.upper()}] {d.description}")

    print(f"\nFull decision trail ({len(final_state.decision_trail)} entries):")
    for entry in final_state.decision_trail:
        cites = "; ".join(entry.cites) if entry.cites else "(no citation)"
        print(f"  [{entry.stage}] {entry.statement}")
        print(f"      cites: {cites}  (confidence={entry.confidence:.2f})")

    out_path = os.path.join(os.path.dirname(__file__), "worked_example_output.json")
    with open(out_path, "w") as f:
        json.dump(final_state.model_dump(mode="json"), f, indent=2)
    print(f"\nFull JSON result written to {out_path}")


if __name__ == "__main__":
    main()
