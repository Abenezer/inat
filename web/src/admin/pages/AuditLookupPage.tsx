import { useState } from "react";
import { ApiError, getAudit } from "../../lib/api";
import type { AuditEvent } from "../../lib/types";

export function AuditLookupPage() {
  const [documentId, setDocumentId] = useState("");
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [searched, setSearched] = useState(false);

  const lookup = async () => {
    if (!documentId) return;
    setBusy(true);
    setError(null);
    setSearched(true);
    try {
      const { audit } = await getAudit(documentId);
      setAudit(audit);
    } catch (e) {
      setAudit([]);
      setError(e instanceof ApiError ? e.message : "Lookup failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4 max-w-3xl">
      <h1 className="text-xl font-bold">Audit lookup</h1>
      <p className="text-sm text-base-content/60">
        The audit trail is per document. Enter a document ID to see who did what, when.
      </p>
      <div className="flex gap-2">
        <input
          className="input input-bordered flex-1 font-mono text-sm"
          placeholder="document UUID"
          value={documentId}
          disabled={busy}
          onChange={(e) => setDocumentId(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") void lookup();
          }}
        />
        <button className="btn btn-primary btn-sm h-12" disabled={busy || !documentId} onClick={lookup}>
          Look up
        </button>
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      {searched && !error && (
        <ul className="timeline timeline-vertical timeline-compact card bg-base-100 shadow p-4">
          {audit.length === 0 && <li className="text-sm text-base-content/60 p-4">No events.</li>}
          {audit.slice().reverse().map((event, i) => (
            <li key={i}>
              <div className="timeline-middle">
                <span className="badge badge-ghost badge-sm">{String(event.action)}</span>
              </div>
              <div className={`timeline-end text-xs ${i > 0 ? "timeline-box" : ""}`}>
                <div className="text-base-content/70">{new Date(String(event.time)).toLocaleString()}</div>
                <div className="text-base-content/50">by {String(event.actor)}</div>
              </div>
              <hr className="bg-base-300" />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
