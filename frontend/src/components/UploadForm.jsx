import React, { useState } from "react";
import { submitClaim } from "../api/client.js";

const DOC_TYPES = [
  ["policy", "Policy"],
  ["claim_form", "Claim form"],
  ["invoice", "Invoice"],
  ["medical_bill", "Medical bill"],
  ["damage_report", "Damage report"],
  ["other", "Other"],
];

function guessDocType(filename) {
  const n = filename.toLowerCase();
  if (n.includes("policy")) return "policy";
  if (n.includes("claim")) return "claim_form";
  if (n.includes("invoice")) return "invoice";
  if (n.includes("medical") || n.includes("bill")) return "medical_bill";
  if (n.includes("damage") || n.includes("assess")) return "damage_report";
  return "other";
}

export default function UploadForm({ onResult }) {
  const [rows, setRows] = useState([]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  function handleFilePick(e) {
    const picked = Array.from(e.target.files).map((file) => ({
      file,
      docType: guessDocType(file.name),
    }));
    setRows((prev) => [...prev, ...picked]);
    e.target.value = "";
  }

  function updateDocType(idx, value) {
    setRows((prev) => prev.map((r, i) => (i === idx ? { ...r, docType: value } : r)));
  }

  function removeRow(idx) {
    setRows((prev) => prev.filter((_, i) => i !== idx));
  }

  async function handleSubmit() {
    if (rows.length === 0) return;
    setSubmitting(true);
    setError(null);
    try {
      const result = await submitClaim(rows.map((r) => r.file), rows.map((r) => r.docType));
      onResult(result);
      setRows([]);
    } catch (e) {
      setError(e.message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="panel">
      <h2 className="section-title">Submit a claim bundle</h2>
      <p className="section-sub">
        Add the policy PDF, claim form and every supporting document (invoices, medical bills,
        damage reports). Each document is read and verified independently.
      </p>

      {error && <div className="error-banner">{error}</div>}

      <div className="upload-grid">
        {rows.map((row, idx) => (
          <div className="upload-row" key={idx}>
            <span title={row.file.name}>
              {row.file.name} <span style={{ color: "var(--muted)", fontSize: 11 }}>
                ({Math.round(row.file.size / 1024)} KB)
              </span>
            </span>
            <select value={row.docType} onChange={(e) => updateDocType(idx, e.target.value)}>
              {DOC_TYPES.map(([val, label]) => (
                <option key={val} value={val}>{label}</option>
              ))}
            </select>
            <button className="remove-btn" onClick={() => removeRow(idx)} aria-label="Remove file">×</button>
          </div>
        ))}
        {rows.length === 0 && (
          <div className="empty-state">No documents added yet.</div>
        )}
      </div>

      <div className="btn-row">
        <label className="btn secondary" style={{ cursor: "pointer" }}>
          + Add documents
          <input type="file" multiple onChange={handleFilePick} style={{ display: "none" }} />
        </label>
        <button className="btn" disabled={rows.length === 0 || submitting} onClick={handleSubmit}>
          {submitting ? "Adjudicating…" : `Run adjudication (${rows.length} doc${rows.length === 1 ? "" : "s"})`}
        </button>
      </div>
    </div>
  );
}
