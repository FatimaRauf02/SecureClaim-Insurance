import React, { useEffect, useState, useCallback } from "react";
import UploadForm from "./components/UploadForm.jsx";
import ClaimsTable from "./components/ClaimsTable.jsx";
import ClaimDetail from "./components/ClaimDetail.jsx";
import { listClaims, getHealth } from "./api/client.js";

const TABS = [
  ["submit", "Submit claim"],
  ["all", "All claims"],
  ["auto_approve", "Auto-approved"],
  ["manual_review", "Manual review"],
  ["fraud_investigation", "Fraud investigation"],
];

export default function App() {
  const [tab, setTab] = useState("submit");
  const [claims, setClaims] = useState([]);
  const [selectedClaimId, setSelectedClaimId] = useState(null);
  const [storageMode, setStorageMode] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);

  useEffect(() => {
    getHealth().then((h) => setStorageMode(h.storage_mode)).catch(() => {});
  }, []);

  const refresh = useCallback((queue) => {
    listClaims(queue === "all" ? undefined : queue)
      .then(setClaims)
      .catch(() => setClaims([]));
  }, []);

  useEffect(() => {
    if (tab !== "submit") {
      setSelectedClaimId(null);
      refresh(tab);
    }
  }, [tab, refreshKey, refresh]);

  function handleSubmitResult(result) {
    setSelectedClaimId(result.claim_id);
    setTab("all");
    setRefreshKey((k) => k + 1);
  }

  return (
    <div className="app-shell">
      <div className="masthead">
        <div>
          <div className="brand">SecureClaim <span>Adjudication Ledger</span></div>
          <div className="tagline">Multi-document claims &amp; fraud screening</div>
        </div>
      </div>

      <div className="tabs">
        {TABS.map(([key, label]) => (
          <button
            key={key}
            className={`tab ${tab === key ? "active" : ""}`}
            onClick={() => setTab(key)}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === "submit" && <UploadForm onResult={handleSubmitResult} />}

      {tab !== "submit" && (
        <div className="panel">
          {selectedClaimId ? (
            <ClaimDetail claimId={selectedClaimId} onBack={() => setSelectedClaimId(null)} />
          ) : (
            <>
              <h2 className="section-title">
                {TABS.find(([k]) => k === tab)?.[1]}
              </h2>
              <p className="section-sub">Click a row to open its full decision trail.</p>
              <ClaimsTable claims={claims} onSelect={setSelectedClaimId} />
            </>
          )}
        </div>
      )}
    </div>
  );
}
