import React from "react";

const QUEUE_LABEL = {
  auto_approve: "Auto-approved",
  manual_review: "Manual review",
  fraud_investigation: "Fraud investigation",
};

export default function ClaimsTable({ claims, onSelect }) {
  if (!claims.length) {
    return <div className="empty-state">No claims processed yet in this queue.</div>;
  }
  return (
    <table className="claims-table">
      <thead>
        <tr>
          <th>Claim ID</th>
          <th>Documents</th>
          <th>Fraud score</th>
          <th>Routing</th>
          <th>Status</th>
        </tr>
      </thead>
      <tbody>
        {claims.map((c) => (
          <tr key={c.claim_id} onClick={() => onSelect(c.claim_id)}>
            <td className="claim-id-mono">{c.claim_id}</td>
            <td>{c.documents?.length ?? 0} docs</td>
            <td className="score-pill">{c.fraud_score?.score ?? "—"}</td>
            <td>
              {c.routing_decision ? (
                <span className={`badge ${c.routing_decision}`}>
                  {QUEUE_LABEL[c.routing_decision] || c.routing_decision}
                </span>
              ) : (
                "—"
              )}
            </td>
            <td>{c.status}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
