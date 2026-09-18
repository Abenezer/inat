import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import {
  ApiError,
  approve,
  changeType,
  correct,
  getAudit,
  getReview,
  listDocumentTypes,
  reject,
  retryDispatch,
} from "../../lib/api";
import type { AuditEvent, DocumentType, ReviewDocument } from "../../lib/types";
import { MetadataForm } from "./MetadataForm";

export function ReviewPage() {
  const { documentId = "" } = useParams();
  const [doc, setDoc] = useState<ReviewDocument | null>(null);
  const [types, setTypes] = useState<DocumentType[]>([]);
  const [audit, setAudit] = useState<AuditEvent[]>([]);
  const [editing, setEditing] = useState<Record<string, unknown>>({});
  const [summary, setSummary] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [review, typeResp, auditResp] = await Promise.all([
        getReview(documentId),
        listDocumentTypes(),
        getAudit(documentId),
      ]);
      setDoc(review);
      setTypes(typeResp.documentTypes);
      setAudit(auditResp.audit);
      setEditing(review.metadata);
      setSummary(review.summary);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load document");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [documentId]);

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-base-200">
        <span className="loading loading-spinner loading-lg"></span>
      </div>
    );
  }

  if (error || !doc) {
    return (
      <div className="min-h-screen bg-base-200 p-8">
        <div className="alert alert-error max-w-xl mx-auto">
          {error ?? "Document not found"}
        </div>
        <div className="text-center mt-4">
          <Link to="/queue" className="btn btn-ghost">
            Back to queue
          </Link>
        </div>
      </div>
    );
  }

  const currentType = types.find((t) => t.code === doc.documentType);
  const fields = currentType?.fields ?? [];
  const isPending = doc.status === "PendingReview";
  const isFailed = doc.status === "DispatchFailed";
  const canEdit = isPending || isFailed;
  const formDirty =
    JSON.stringify(editing) !== JSON.stringify(doc.metadata) ||
    summary !== doc.summary;

  const runAction = async (fn: () => Promise<unknown>, ok: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await fn();
      setMessage(ok);
      await load();
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Action failed");
    } finally {
      setBusy(false);
    }
  };

  // Dispatch, reject and retry all act on the stored metadata, so persist any
  // unsaved form corrections first — otherwise the user's edits are lost.
  const withCorrections = (fn: () => Promise<unknown>) => async () => {
    if (formDirty) {
      await correct(documentId, editing, summary);
    }
    await fn();
  };

  return (
    <div className="min-h-screen bg-base-200">
      <div className="navbar bg-base-100 shadow">
        <div className="flex-1">
          <Link to="/queue" className="btn btn-ghost btn-sm">
            ← Queue
          </Link>
          <span className="text-lg font-bold px-2">Review {doc.docNumber}</span>
        </div>
        <div className="flex-none">
          <span
            className={`badge ${
              doc.status === "PendingReview"
                ? "badge-info"
                : doc.status === "DispatchFailed"
                  ? "badge-error"
                  : doc.status === "Dispatching"
                    ? "badge-warning"
                    : "badge-success"
            }`}
          >
            {doc.status}
          </span>
        </div>
      </div>

      <div className="max-w-6xl mx-auto p-4 grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="space-y-4">
          <div className="card bg-base-100 shadow">
            <div className="card-body">
              <h2 className="card-title text-sm">Original document</h2>
              {doc.fileUrl ? (
                doc.contentType?.startsWith("image/") ? (
                  <img
                    src={doc.fileUrl}
                    alt="Document preview"
                    className="rounded-box border border-base-300 max-h-[70vh] w-auto"
                  />
                ) : (
                  <div className="flex flex-col items-center gap-2 py-8">
                    <p className="text-base-content/60">
                      PDF preview not rendered in-browser.
                    </p>
                    <a
                      href={doc.fileUrl}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-primary"
                    >
                      Open original
                    </a>
                  </div>
                )
              ) : (
                <p className="text-base-content/60">No source file.</p>
              )}
            </div>
          </div>

          <div className="card bg-base-100 shadow">
            <div className="card-body">
              <h2 className="card-title text-sm">Summary</h2>
              {canEdit ? (
                <textarea
                  className="textarea textarea-bordered w-full text-sm min-h-32"
                  value={summary}
                  disabled={busy}
                  onChange={(e) => setSummary(e.target.value)}
                />
              ) : (
                <p className="text-sm whitespace-pre-wrap">{doc.summary}</p>
              )}
              <div className="divider my-1"></div>
              <dl className="grid grid-cols-2 gap-2 text-sm">
                <dt className="text-base-content/60">Type</dt>
                <dd className="text-right">{doc.documentType ?? "—"}</dd>
                <dt className="text-base-content/60">Confidence</dt>
                <dd className="text-right">
                  {doc.confidence != null
                    ? `${Math.round(doc.confidence * 100)}%`
                    : "—"}
                </dd>
                <dt className="text-base-content/60">Submitted by</dt>
                <dd className="text-right">{doc.submittedBy}</dd>
              </dl>
            </div>
          </div>
        </div>

        <div className="space-y-4">
          <div className="card bg-base-100 shadow">
            <div className="card-body">
              <div className="flex items-center justify-between">
                <h2 className="card-title text-sm">Extracted metadata</h2>
                <div className="flex items-center gap-2">
                  {canEdit && currentType && (
                    <select
                      className="select select-bordered select-sm"
                      value={doc.documentType ?? ""}
                      disabled={busy}
                      onChange={async (e) => {
                        const code = e.target.value;
                        if (!code || code === doc.documentType) return;
                        await runAction(
                          () => changeType(documentId, code),
                          "Type changed and metadata re-extracted",
                        );
                      }}
                    >
                      <option value="" disabled>
                        Change type…
                      </option>
                      {types.map((t) => (
                        <option key={t.code} value={t.code}>
                          {t.name}
                        </option>
                      ))}
                    </select>
                  )}
                </div>
              </div>

              {fields.length === 0 ? (
                <p className="text-sm text-base-content/60">
                  No schema available for this type; corrections disabled.
                </p>
              ) : (
                <MetadataForm
                  fields={fields}
                  metadata={editing}
                  onChange={setEditing}
                  disabled={!canEdit}
                />
              )}

              {message && (
                <div className="alert alert-info text-sm mt-2">{message}</div>
              )}

              <div className="card-actions justify-end mt-4">
                {isPending && (
                  <>
                    <button
                      className="btn btn-ghost"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () => correct(documentId, editing, summary),
                          "Corrections saved",
                        )
                      }
                    >
                      Save corrections
                    </button>
                    <button
                      className="btn btn-error"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          withCorrections(() => reject(documentId)),
                          "Document rejected",
                        )
                      }
                    >
                      Reject
                    </button>
                    <button
                      className="btn btn-primary"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          withCorrections(() => approve(documentId)),
                          "Approved and dispatched",
                        )
                      }
                    >
                      Confirm & dispatch
                    </button>
                  </>
                )}
                {isFailed && (
                  <>
                    <button
                      className="btn btn-ghost"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          () => correct(documentId, editing, summary),
                          "Corrections saved",
                        )
                      }
                    >
                      Save corrections
                    </button>
                    <button
                      className="btn btn-warning"
                      disabled={busy}
                      onClick={() =>
                        runAction(
                          withCorrections(() => retryDispatch(documentId)),
                          "Dispatch retried",
                        )
                      }
                    >
                      Retry dispatch
                    </button>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="card bg-base-100 shadow">
            <details className="collapse collapse-arrow">
              <summary className="collapse-title text-sm font-semibold min-h-0 py-4">
                <h2 className="card-title text-sm">Audit trail</h2>
              </summary>
              <div className="collapse-content">
                <ul className="timeline timeline-vertical timeline-compact">
                  {audit
                    .slice()
                    .reverse()
                    .map((event, i) => (
                      <li key={i}>
                        <div className="timeline-middle">
                          <span className="badge badge-ghost badge-sm">
                            {event.action}
                          </span>
                        </div>
                        <div
                          className={`timeline-end text-xs ${i > 0 ? "timeline-box" : ""}`}
                        >
                          <div className="text-base-content/70">
                            {new Date(event.time).toLocaleString()}
                          </div>
                          <div className="text-base-content/50">
                            by {event.actor}
                          </div>
                          {Object.entries(event)
                            .filter(
                              ([key]) =>
                                key !== "action" &&
                                key !== "actor" &&
                                key !== "time",
                            )
                            .map(([key, value]) => (
                              <div
                                key={key}
                                className="mt-0.5 text-base-content/60"
                              >
                                <span className="font-medium">{key}: </span>
                                <span className="break-all whitespace-pre-wrap">
                                  {typeof value === "string"
                                    ? value
                                    : JSON.stringify(value, null, 1)}
                                </span>
                              </div>
                            ))}
                        </div>
                        <hr className="bg-base-300" />
                      </li>
                    ))}
                </ul>
              </div>
            </details>
          </div>
        </div>
      </div>
    </div>
  );
}
