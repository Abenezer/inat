import { useEffect, useState } from "react";
import { ApiError } from "../../lib/api";
import { createConnector, listConnectors, updateConnector, type Connector } from "../../lib/adminApi";

export function ConnectorsPage() {
  const [connectors, setConnectors] = useState<Connector[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [form, setForm] = useState({ name: "", url: "", apiKey: "", documentTypes: "", contract: "generic" });

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const { connectors } = await listConnectors();
      setConnectors(connectors);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed to load connectors");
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
      await createConnector({
        name: form.name,
        url: form.url,
        apiKey: form.apiKey,
        enabled: true,
        documentTypes: form.documentTypes.split(",").map((s) => s.trim()).filter(Boolean),
        contract: form.contract,
      });
      setForm({ name: "", url: "", apiKey: "", documentTypes: "", contract: "generic" });
      setMessage("Connector created");
      await load();
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Create failed");
    } finally {
      setBusy(false);
    }
  };

  const toggle = async (c: Connector) => {
    setBusy(true);
    try {
      await updateConnector(c.id, { enabled: !c.enabled });
      await load();
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Update failed");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-4">
      <h1 className="text-xl font-bold">Connectors</h1>
      {error && <div className="alert alert-error">{error}</div>}
      {message && <div className="alert alert-info">{message}</div>}

      <div className="card bg-base-100 shadow">
        <div className="card-body">
          <h2 className="card-title text-sm">New connector</h2>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            <input className="input input-bordered w-full" placeholder="Name" value={form.name} disabled={busy} onChange={(e) => setForm({ ...form, name: e.target.value })} />
            <input className="input input-bordered w-full" placeholder="https://target/hook" value={form.url} disabled={busy} onChange={(e) => setForm({ ...form, url: e.target.value })} />
            <input className="input input-bordered w-full" placeholder="truAuth API key" value={form.apiKey} disabled={busy} onChange={(e) => setForm({ ...form, apiKey: e.target.value })} />
            <input className="input input-bordered w-full" placeholder="document types (comma separated codes)" value={form.documentTypes} disabled={busy} onChange={(e) => setForm({ ...form, documentTypes: e.target.value })} />
            <select className="select select-bordered w-full" value={form.contract} disabled={busy} onChange={(e) => setForm({ ...form, contract: e.target.value })}>
              <option value="generic">generic</option>
              <option value="efoy-invoice">efoy-invoice</option>
            </select>
          </div>
          <div className="card-actions justify-end mt-2">
            <button className="btn btn-primary btn-sm" disabled={busy || !form.name || !form.url} onClick={create}>
              Create
            </button>
          </div>
        </div>
      </div>

      {loading ? (
        <div className="flex justify-center py-8"><span className="loading loading-spinner loading-lg"></span></div>
      ) : (
        <div className="overflow-x-auto rounded-box shadow bg-base-100">
          <table className="table">
            <thead><tr><th>Name</th><th>URL</th><th>Key</th><th>Types</th><th>Contract</th><th>Enabled</th><th></th></tr></thead>
            <tbody>
              {connectors.map((c) => (
                <tr key={c.id} className="hover">
                  <td>{c.name}</td>
                  <td className="max-w-xs truncate text-xs">{c.url}</td>
                  <td className="font-mono text-xs">{c.apiKey || "—"}</td>
                  <td className="text-xs">{c.documentTypes.join(", ") || "—"}</td>
                  <td><span className="badge badge-outline">{c.contract}</span></td>
                  <td>{c.enabled ? <span className="badge badge-success">on</span> : <span className="badge badge-ghost">off</span>}</td>
                  <td>
                    <button className="btn btn-ghost btn-sm" disabled={busy} onClick={() => toggle(c)}>
                      {c.enabled ? "Disable" : "Enable"}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {connectors.length === 0 && <div className="p-6 text-center text-base-content/60 text-sm">No connectors yet.</div>}
        </div>
      )}
    </div>
  );
}
