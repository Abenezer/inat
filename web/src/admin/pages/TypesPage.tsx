import { useEffect, useState } from "react";
import { ApiError } from "../../lib/api";
import { createDocumentType, listAdminDocumentTypes, type AdminDocumentType } from "../../lib/adminApi";

const FIELD_TYPES = ["string", "number", "date", "currency", "email", "line_items"];

interface FieldDraft {
  field: string;
  label: string;
  type: string;
  required: boolean;
}

export function TypesPage() {
  const [types, setTypes] = useState<AdminDocumentType[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [name, setName] = useState("");
  const [code, setCode] = useState("");
  const [description, setDescription] = useState("");
  const [fields, setFields] = useState<FieldDraft[]>([{ field: "", label: "", type: "string", required: false }]);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const { documentTypes } = await listAdminDocumentTypes();
      setTypes(documentTypes);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load document types");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const create = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await createDocumentType({
        name,
        code,
        description,
        fields: fields
          .filter((f) => f.field && f.label)
          .map((f) => ({ field: f.field, type: f.type, label: f.label, description: "", hint: "", required: f.required, pattern: "" })),
      });
      setName("");
      setCode("");
      setDescription("");
      setFields([{ field: "", label: "", type: "string", required: false }]);
      setMessage("Document type created");
      await load();
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Create failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Document types</h1>
      {error && <div className="alert alert-error">{error}</div>}
      {message && <div className="alert alert-info">{message}</div>}

      <div className="card bg-base-100 shadow">
        <div className="card-body">
          <h2 className="card-title text-sm">New custom type</h2>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2">
            <input className="input input-bordered w-full" placeholder="Name" value={name} disabled={busy} onChange={(e) => setName(e.target.value)} />
            <input className="input input-bordered w-full" placeholder="code (e.g. delivery-note)" value={code} disabled={busy} onChange={(e) => setCode(e.target.value)} />
            <input className="input input-bordered w-full" placeholder="Description" value={description} disabled={busy} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="space-y-2 mt-2">
            {fields.map((f, i) => (
              <div key={i} className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                <input className="input input-bordered input-sm" placeholder="field" value={f.field} disabled={busy} onChange={(e) => setFields(fields.map((x, j) => (j === i ? { ...x, field: e.target.value } : x)))} />
                <input className="input input-bordered input-sm" placeholder="Label" value={f.label} disabled={busy} onChange={(e) => setFields(fields.map((x, j) => (j === i ? { ...x, label: e.target.value } : x)))} />
                <select className="select select-bordered select-sm" value={f.type} disabled={busy} onChange={(e) => setFields(fields.map((x, j) => (j === i ? { ...x, type: e.target.value } : x)))}>
                  {FIELD_TYPES.map((t) => (
                    <option key={t} value={t}>{t}</option>
                  ))}
                </select>
                <label className="label cursor-pointer justify-start gap-2">
                  <input type="checkbox" className="checkbox checkbox-sm" checked={f.required} disabled={busy} onChange={(e) => setFields(fields.map((x, j) => (j === i ? { ...x, required: e.target.checked } : x)))} />
                  <span className="label-text text-xs">required</span>
                </label>
                <button className="btn btn-ghost btn-sm text-error" disabled={busy || fields.length === 1} onClick={() => setFields(fields.filter((_, j) => j !== i))}>✕</button>
              </div>
            ))}
            <button className="btn btn-outline btn-sm" disabled={busy} onClick={() => setFields([...fields, { field: "", label: "", type: "string", required: false }])}>
              + Add field
            </button>
          </div>
          <div className="card-actions justify-end mt-2">
            <button className="btn btn-primary btn-sm" disabled={busy || !name || !code} onClick={create}>
              Create type
            </button>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-8"><span className="loading loading-spinner loading-lg"></span></div>
      ) : (
        <div className="overflow-x-auto rounded-box shadow bg-base-100">
          <table className="table">
            <thead><tr><th>Name</th><th>Code</th><th>Kind</th><th>Fields</th></tr></thead>
            <tbody>
              {types.map((t) => (
                <tr key={t.code} className="hover">
                  <td>{t.name}</td>
                  <td className="font-mono text-xs">{t.code}</td>
                  <td>{t.isSystem ? <span className="badge badge-ghost">system</span> : <span className="badge badge-primary">custom</span>}</td>
                  <td className="text-xs">{t.fields.length}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
