import type {
  AuditEvent,
  DocumentStatus,
  DocumentType,
  QueueEntry,
  ReviewDocument,
} from "./types";

// truAuth sign-in page (truauth/docs/integration.md "Redirect-based login").
// Baked in at build time by rspack (see rspack.config.ts).
const AUTH_URL = process.env.INAT_AUTH_URL || "https://iam.truwrk.com";

function signInRedirect(): never {
  const returnUrl = encodeURIComponent(window.location.href);
  window.location.href = `${AUTH_URL}/auth/signin?returnUrl=${returnUrl}`;
  throw new Error("redirecting to truAuth sign-in");
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    if (res.status === 401) signInRedirect();
    const detail = await safeDetail(res);
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

async function safeDetail(res: Response): Promise<string> {
  try {
    const body = await res.json();
    if (typeof body?.detail === "string") return body.detail;
    if (Array.isArray(body?.detail)) return JSON.stringify(body.detail);
  } catch {
    /* fall through to generic message */
  }
  return res.statusText;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    detail: string,
  ) {
    super(detail);
    this.name = "ApiError";
  }
}

export function listDocuments(statuses: DocumentStatus[]): Promise<{ documents: QueueEntry[] }> {
  const q = statuses.map((s) => `status=${encodeURIComponent(s)}`).join("&");
  return request<{ documents: QueueEntry[] }>(`/v1/documents?${q}`);
}

export function getReview(documentId: string): Promise<ReviewDocument> {
  return request<ReviewDocument>(`/v1/review/${documentId}`);
}

export function getAudit(documentId: string): Promise<{ documentId: string; audit: AuditEvent[] }> {
  return request<{ documentId: string; audit: AuditEvent[] }>(`/v1/review/${documentId}/audit`);
}

export function listDocumentTypes(): Promise<{ documentTypes: DocumentType[] }> {
  return request<{ documentTypes: DocumentType[] }>("/v1/document-types");
}

export function approve(documentId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/v1/review/${documentId}/approve`, { method: "POST" });
}

export function reject(documentId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/v1/review/${documentId}/reject`, { method: "POST" });
}

export function correct(
  documentId: string,
  fields: Record<string, unknown>,
  summary?: string,
): Promise<{ status: string; humanCorrected: boolean }> {
  return request<{ status: string; humanCorrected: boolean }>(`/v1/review/${documentId}/correct`, {
    method: "POST",
    body: JSON.stringify(
      summary === undefined ? { fields } : { fields, summary },
    ),
  });
}

export function changeType(
  documentId: string,
  documentType: string,
): Promise<{ status: string; documentType: string }> {
  return request<{ status: string; documentType: string }>(`/v1/review/${documentId}/change-type`, {
    method: "POST",
    body: JSON.stringify({ documentType }),
  });
}

export function retryDispatch(documentId: string): Promise<{ status: string }> {
  return request<{ status: string }>(`/v1/review/${documentId}/retry-dispatch`, { method: "POST" });
}