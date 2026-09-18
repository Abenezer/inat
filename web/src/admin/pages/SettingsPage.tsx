import { useEffect, useState } from "react";
import { ApiError } from "../../lib/api";
import { getSettings, updateSettings } from "../../lib/adminApi";

export function SettingsPage() {
  const [phone, setPhone] = useState("");
  const [context, setContext] = useState("");
  const [template, setTemplate] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const s = await getSettings();
        setPhone(s.notificationPhone ?? "");
        setContext(s.businessContext ?? "");
        setTemplate(s.businessContextTemplate ?? "");
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "Failed to load settings");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const save = async () => {
    setBusy(true);
    setMessage(null);
    try {
      await updateSettings({ notificationPhone: phone, businessContext: context });
      setMessage("Settings saved");
    } catch (e) {
      setMessage(e instanceof ApiError ? e.message : "Save failed");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <div className="flex justify-center py-16"><span className="loading loading-spinner loading-lg"></span></div>
    );
  }

  return (
    <div className="space-y-4 max-w-3xl">
      <h1 className="text-xl font-bold">Settings</h1>
      {error && <div className="alert alert-error">{error}</div>}
      {message && <div className="alert alert-info">{message}</div>}

      <div className="card bg-base-100 shadow">
        <div className="card-body space-y-4">
          <div className="form-control">
            <label className="label"><span className="label-text">notificationPhone (catchId)</span></label>
            <input className="input input-bordered w-full" placeholder="+2519…" value={phone} disabled={busy} onChange={(e) => setPhone(e.target.value)} />
            <p className="text-xs text-base-content/60 mt-1">Receives ReviewRequested / dispatch notifications via catch.</p>
          </div>
          <div className="form-control">
            <label className="label"><span className="label-text">Business context</span></label>
            <textarea
              className="textarea textarea-bordered w-full min-h-40 text-sm"
              placeholder={template || "Business name, customers, vendors, products, terminology…"}
              value={context}
              disabled={busy}
              onChange={(e) => setContext(e.target.value)}
            />
            <p className="text-xs text-base-content/60 mt-1">Free text injected into every LLM call (classification, extraction, summaries).</p>
          </div>
          <div className="card-actions justify-end">
            <button className="btn btn-primary btn-sm" disabled={busy || !phone} onClick={save}>
              Save settings
            </button>
          </div>
        </div>
      </div>

      <div className="card bg-base-100 shadow">
        <div className="card-body">
          <h2 className="card-title text-sm">Storage</h2>
          <p className="text-sm text-base-content/60">
            Storage credentials stay operator-only in V1 — there is no tenant path to read or modify them.
          </p>
        </div>
      </div>
    </div>
  );
}
