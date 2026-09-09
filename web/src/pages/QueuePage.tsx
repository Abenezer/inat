import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { ApiError, listDocuments } from "../lib/api";
import type { DocumentStatus, QueueEntry } from "../lib/types";

const TABS: { key: DocumentStatus; label: string; icon: string }[] = [
  { key: "PendingReview", label: "Pending review", icon: "🕓" },
  { key: "DispatchFailed", label: "Dispatch failed", icon: "⚠️" },
  { key: "Dispatching", label: "Dispatching", icon: "📤" },
  { key: "Completed", label: "Completed", icon: "✅" },
];

export function QueuePage() {
  const [active, setActive] = useState<DocumentStatus>("PendingReview");
  const [docs, setDocs] = useState<QueueEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);
    listDocuments([active])
      .then(({ documents }) => {
        if (!cancelled) setDocs(documents);
      })
      .catch((e: unknown) => {
        if (!cancelled) {
          setDocs([]);
          setError(e instanceof ApiError ? e.message : "Failed to load documents");
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [active]);

  return (
    <div className="min-h-screen bg-base-200">
      <div className="navbar bg-base-100 shadow">
        <div className="flex-1">
          <span className="text-lg font-bold px-2">in@ review</span>
        </div>
        <div className="flex-none">
          <button className="btn btn-ghost btn-sm" onClick={() => setActive((t) => t)}>
            Refresh
          </button>
        </div>
      </div>

      <div className="max-w-5xl mx-auto p-4">
        <div role="tablist" className="tabs tabs-boxed tabs-lg mb-4">
          {TABS.map((tab) => (
            <button
              key={tab.key}
              role="tab"
              className={`tab ${active === tab.key ? "tab-active" : ""}`}
              onClick={() => setActive(tab.key)}
            >
              {tab.icon} {tab.label}
            </button>
          ))}
        </div>

        {error && <div className="alert alert-error mb-4">{error}</div>}

        {loading ? (
          <div className="flex justify-center py-16">
            <span className="loading loading-spinner loading-lg"></span>
          </div>
        ) : docs.length === 0 ? (
          <div className="card bg-base-100 shadow">
            <div className="card-body text-center text-base-content/60">
              No documents in this state.
            </div>
          </div>
        ) : (
          <div className="overflow-x-auto rounded-box shadow bg-base-100">
            <table className="table">
              <thead>
                <tr>
                  <th>Doc</th>
                  <th>Type</th>
                  <th>Summary</th>
                  <th>Confidence</th>
                  <th>Submitted by</th>
                  <th>Status</th>
                  <th></th>
                </tr>
              </thead>
              <tbody>
                {docs.map((doc) => (
                  <tr key={doc.documentId} className="hover">
                    <td className="font-mono text-xs">{doc.docNumber}</td>
                    <td>
                      <span className="badge badge-outline">{doc.documentType ?? "—"}</span>
                    </td>
                    <td className="max-w-md truncate">{doc.summary}</td>
                    <td>
                      {doc.confidence != null ? (
                        <span
                          className={`badge ${
                            doc.confidence >= 0.8
                              ? "badge-success"
                              : doc.confidence >= 0.5
                                ? "badge-warning"
                                : "badge-error"
                          }`}
                        >
                          {Math.round(doc.confidence * 100)}%
                        </span>
                      ) : (
                        "—"
                      )}
                    </td>
                    <td>{doc.submittedBy}</td>
                    <td>
                      <span
                        className={`badge ${
                          doc.status === "PendingReview"
                            ? "badge-info"
                            : doc.status === "DispatchFailed"
                              ? "badge-error"
                              : "badge-warning"
                        }`}
                      >
                        {doc.status}
                      </span>
                    </td>
                    <td>
                      <Link to={`/review/${doc.documentId}`} className="btn btn-primary btn-sm">
                        Review
                      </Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}