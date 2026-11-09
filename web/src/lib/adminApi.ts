import { ApiError } from "./api";

async function adminRequest<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    credentials: "include",
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const body = await res.json();
      if (typeof body?.detail === "string") detail = body.detail;
      else if (Array.isArray(body?.detail)) detail = JSON.stringify(body.detail);
    } catch {
      /* keep generic message */
    }
    throw new ApiError(res.status, detail);
  }
  return (await res.json()) as T;
}

export interface Connector {
  id: string;
  name: string;
  url: string;
  apiKey: string;
  enabled: boolean;
  documentTypes: string[];
  contract: string;
}

export interface AdminDocumentType {
  code: string;
  name: string;
  description?: string;
  isSystem: boolean;
  fields: { field: string; type: string; label: string; description: string; hint: string; required: boolean; pattern: string }[];
}

export interface StorageSettings {
  enabled: boolean;
  bucket: string;
  endpoint: string;
  region: string;
  secure: boolean;
  pathStyle: boolean;
  accessKey: string;
  secretKey: string;
}

export interface StorageConfigInput {
  bucket: string;
  endpoint: string;
  accessKey: string;
  secretKey: string;
  region?: string;
  secure: boolean;
  pathStyle: boolean;
}

export interface Settings {
  notificationPhone: string;
  notificationChannels: string[];
  businessContext: string;
  businessContextTemplate?: string;
  storage: StorageSettings;
}

export function listConnectors(): Promise<{ connectors: Connector[] }> {
  return adminRequest<{ connectors: Connector[] }>("/v1/connectors");
}

export function createConnector(body: {
  name: string;
  url: string;
  apiKey: string;
  enabled: boolean;
  documentTypes: string[];
  contract: string;
}): Promise<Connector> {
  return adminRequest<Connector>("/v1/connectors", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function updateConnector(
  id: string,
  body: Partial<{ name: string; url: string; apiKey: string; enabled: boolean; documentTypes: string[]; contract: string }>,
): Promise<Connector> {
  return adminRequest<Connector>(`/v1/connectors/${id}`, {
    method: "PUT",
    body: JSON.stringify(body),
  });
}

export function listAdminDocumentTypes(): Promise<{ documentTypes: AdminDocumentType[] }> {
  return adminRequest<{ documentTypes: AdminDocumentType[] }>("/v1/document-types");
}

export function createDocumentType(body: {
  name: string;
  code: string;
  description: string;
  fields: { field: string; type: string; label: string; description: string; hint: string; required: boolean; pattern: string }[];
}): Promise<AdminDocumentType> {
  return adminRequest<AdminDocumentType>("/v1/document-types", {
    method: "POST",
    body: JSON.stringify(body),
  });
}

export function getSettings(): Promise<Settings> {
  return adminRequest<Settings>("/v1/settings");
}

export function updateSettings(body: {
  notificationPhone: string;
  notificationChannels?: string[];
  businessContext?: string;
  storage?: { enabled: boolean; config?: StorageConfigInput };
}): Promise<Settings> {
  return adminRequest<Settings>("/v1/settings", {
    method: "PUT",
    body: JSON.stringify(body),
  });
}
