const BASE = "/api";

export async function submitClaim(files, docTypes) {
  const form = new FormData();
  files.forEach((f) => form.append("files", f));
  docTypes.forEach((dt) => form.append("doc_types", dt));
  const res = await fetch(`${BASE}/claims/submit`, { method: "POST", body: form });
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`Submit failed (${res.status}): ${body}`);
  }
  return res.json();
}

export async function listClaims(queue) {
  const url = queue ? `${BASE}/claims/?queue=${queue}` : `${BASE}/claims/`;
  const res = await fetch(url);
  if (!res.ok) throw new Error("Failed to list claims");
  return res.json();
}

export async function getClaim(claimId) {
  const res = await fetch(`${BASE}/claims/${claimId}`);
  if (!res.ok) throw new Error("Failed to fetch claim");
  return res.json();
}

export async function getDecisionTrail(claimId) {
  const res = await fetch(`${BASE}/claims/${claimId}/decision-trail`);
  if (!res.ok) throw new Error("Failed to fetch decision trail");
  return res.json();
}

export async function getHealth() {
  const res = await fetch(`${BASE}/health`);
  if (!res.ok) throw new Error("Failed health check");
  return res.json();
}
