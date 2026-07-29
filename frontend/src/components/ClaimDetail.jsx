import React, { useEffect, useState } from "react";
import { getClaim, getDecisionTrail } from "../api/client.js";

const QUEUE_LABEL = {
  auto_approve: "Auto-approved",
  manual_review: "Manual review",
  fraud_investigation: "Fraud investigation",
};

export default function ClaimDetail({ claimId, onBack }) {
  const [claim, setClaim] = useState(null);
  const [trail, setTrail] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    Promise.all([getClaim(claimId), getDecisionTrail(claimId)])
      .then(([c, t]) => {
        if (cancelled) return;
        setClaim(c);
        setTrail(t);
      })
      .catch((e) => !cancelled && setError(e.message))
      .finally(() => !cancelled && setLoading(false));
    return () => { cancelled = true; };
  }, [claimId]);

  if (loading) return <div className="empty-state">Loading claim…</div>;
  if (error) return <div className="error-banner">{error}</div>;
  if (!claim) return null;

  const score = claim.fraud_score?.score;

  return (
    <div>
      <span className="back-link" onClick={onBack}>&larr; Back to queue</span>

      <div className="detail-grid">
        <div>
          <div className="score-card">
            <div className="score-number">{score ?? "—"}</div>
            <div className="score-label">Fraud-risk score / 100</div>
            {claim.routing_decision && (
              <div style={{ marginTop: 10 }}>
                <span className={`badge ${claim.routing_decision}`}>
                  {QUEUE_LABEL[claim.routing_decision] || claim.routing_decision}
                </span>
              </div>
            )}
            {claim.fraud_score?.rationale?.length > 0 && (
              <ul className="rationale-list">
                {claim.fraud_score.rationale.map((r, i) => (
                  <li key={i}>{r}</li>
                ))}
              </ul>
            )}
          </div>

          <div style={{ marginTop: 16 }}>
            <div className="trail-stage" style={{ marginBottom: 8 }}>Bundle ({claim.documents?.length ?? 0} docs)</div>
            <div className="doc-list">
              {claim.documents?.map((d) => (
                <span className="doc-chip" key={d.doc_id} title={d.doc_id}>
                  {d.filename} · conf {d.ocr_confidence?.toFixed(2)}
                  {d.ingestion_error ? " ⚠" : ""}
                </span>
              ))}
            </div>
          </div>

          {claim.discrepancies?.length > 0 && (
            <div style={{ marginTop: 20 }}>
              <div className="trail-stage" style={{ marginBottom: 6 }}>
                Discrepancies ({claim.discrepancies.length})
              </div>
              {claim.discrepancies.map((d) => (
                <div className="discrepancy-row" key={d.discrepancy_id}>
                  <span className={`severity-tag ${d.severity}`}>{d.severity}</span>
                  <span>{d.description}</span>
                </div>
              ))}
            </div>
          )}
        </div>

        <div>
          <h2 className="section-title">Decision trail</h2>
          <p className="section-sub">
            Every conclusion cites the exact source document and location it was drawn from.
          </p>
          {trail.map((entry) => (
            <div
              className={`trail-entry ${claim.status === "halted" && entry.stage === "halted_exit" ? "severity-halted" : ""}`}
              key={entry.entry_id}
            >
              <div className="trail-stage">{entry.stage}</div>
              <div className="trail-statement">{entry.statement}</div>
              <div>
                {entry.cites?.map((c, i) => (
                  <span className="cite-chip" key={i}>{c}</span>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
