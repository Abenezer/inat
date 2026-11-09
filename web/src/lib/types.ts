export type DocumentStatus =
  | "PendingReview"
  | "DispatchFailed"
  | "Dispatching"
  | "Approved"
  | "Rejected"
  | "Completed"
  | "Received"
  | "Processing"
  | "Failed";

export type FieldType = "string" | "number" | "date" | "currency" | "email" | "line_items";

export interface DocField {
  field: string;
  type: FieldType;
  label: string;
  description: string;
  hint: string;
  required: boolean;
  pattern: string;
}

export interface DocumentType {
  code: string;
  name: string;
  isSystem: boolean;
  fields: DocField[];
}

export interface QueueEntry {
  documentId: string;
  docNumber: string;
  status: DocumentStatus;
  documentType: string | null;
  metadata: Record<string, unknown>;
  summary: string;
  confidence: number | null;
  submittedBy: string;
  contentType: string;
  createdAt: string;
}

export interface ReviewDocument {
  documentId: string;
  docNumber: string;
  status: DocumentStatus;
  documentType: string | null;
  metadata: Record<string, unknown>;
  summary: string;
  confidence: number | null;
  submittedBy: string;
  contentType: string;
  fileUrl: string | null;
}

export interface AuditEvent {
  action: string;
  actor: string;
  time: string;
  [key: string]: unknown;
}

export interface LineItem {
  description: string;
  quantity: string;
  unitPrice: string;
  vatRate: string;
  amount: string;
}