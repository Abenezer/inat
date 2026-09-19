import { useEffect, useState } from "react";
import { ApiError } from "../../lib/api";
import { getSettings, updateSettings, type StorageSettings } from "../../lib/adminApi";

const CHANNEL_OPTIONS = ["TELEGRAM", "EMAIL", "SMS"] as const;
const DEFAULT_CHANNELS = ["TELEGRAM", "EMAIL"];

const EMPTY_STORAGE: StorageSettings = {
  enabled: false,
  bucket: "",
  endpoint: "",
  region: "",
  secure: false,
  pathStyle: true,
  accessKey: "",
  secretKey: "",
};

export function SettingsPage() {
  const [phone, setPhone] = useState("");
  const [channels, setChannels] = useState<string[]>(DEFAULT_CHANNELS);
  const [context, setContext] = useState("");
  const [template, setTemplate] = useState("");
  const [storage, setStorage] = useState<StorageSettings>(EMPTY_STORAGE);
  const [accessKey, setAccessKey] = useState("");
  const [secretKey, setSecretKey] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    (async () => {
      try {
        const s = await getSettings();
        setPhone(s.notificationPhone ?? "");
        setChannels(s.notificationChannels ?? DEFAULT_CHANNELS);
        setContext(s.businessContext ?? "");
        setTemplate(s.businessContextTemplate ?? "");
        setStorage(s.storage ?? EMPTY_STORAGE);
      } catch (e) {
        setError(e instanceof ApiError ? e.message : "Failed to load settings");
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const update = (patch: Partial<StorageSettings>) =>
    setStorage((prev) => ({ ...prev, ...patch }));

  const toggleChannel = (channel: string, on: boolean) =>
    setChannels((prev) =>
      on ? [...prev.filter((c) => c !== channel), channel] : prev.filter((c) => c !== channel),
    );

  const save = async () => {
    setBusy(true);
    setMessage(null);
    try {
      const saved = await updateSettings({
        notificationPhone: phone,
        notificationChannels: channels,
        businessContext: context,
        storage: storage.enabled
          ? {
              enabled: true,
              config: {
                bucket: storage.bucket,
                endpoint: storage.endpoint,
                accessKey,
                secretKey,
                region: storage.region || undefined,
                secure: storage.secure,
                pathStyle: storage.pathStyle,
              },
            }
          : { enabled: false },
      });
      setStorage(saved.storage ?? EMPTY_STORAGE);
      setAccessKey("");
      setSecretKey("");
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
            <label className="label"><span className="label-text">Notification channels</span></label>
            <div className="flex flex-wrap gap-6">
              {CHANNEL_OPTIONS.map((channel) => (
                <label key={channel} className="label cursor-pointer justify-start gap-3">
                  <input
                    type="checkbox"
                    className="checkbox checkbox-sm"
                    checked={channels.includes(channel)}
                    disabled={busy}
                    onChange={(e) => toggleChannel(channel, e.target.checked)}
                  />
                  <span className="label-text">{channel}</span>
                </label>
              ))}
            </div>
            <p className="text-xs text-base-content/60 mt-1">
              Where catch delivers messages. With none selected, no messages are sent.
            </p>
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

          <div className="divider my-0"></div>

          <div className="form-control">
            <label className="label cursor-pointer justify-start gap-3">
              <input
                type="checkbox"
                className="toggle toggle-primary"
                checked={storage.enabled}
                disabled={busy}
                onChange={(e) => update({ enabled: e.target.checked })}
              />
              <span className="label-text font-medium">Use custom S3 storage</span>
            </label>
            <p className="text-xs text-base-content/60">
              Off: documents are stored in the platform-managed bucket. On: this tenant&apos;s documents use the S3-compatible endpoint below.
            </p>
          </div>

          {storage.enabled && (
            <div className="space-y-4">
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                <div className="form-control">
                  <label className="label"><span className="label-text">Bucket</span></label>
                  <input className="input input-bordered w-full" placeholder="tenant-documents" value={storage.bucket} disabled={busy} onChange={(e) => update({ bucket: e.target.value })} />
                </div>
                <div className="form-control">
                  <label className="label"><span className="label-text">Endpoint</span></label>
                  <input className="input input-bordered w-full" placeholder="s3.example.com:9000" value={storage.endpoint} disabled={busy} onChange={(e) => update({ endpoint: e.target.value })} />
                </div>
                <div className="form-control">
                  <label className="label"><span className="label-text">Access key</span></label>
                  <input
                    className="input input-bordered w-full"
                    placeholder={storage.accessKey || "access key"}
                    value={accessKey}
                    disabled={busy}
                    onChange={(e) => setAccessKey(e.target.value)}
                  />
                </div>
                <div className="form-control">
                  <label className="label"><span className="label-text">Secret key</span></label>
                  <input
                    className="input input-bordered w-full"
                    placeholder={storage.secretKey || "secret key"}
                    value={secretKey}
                    disabled={busy}
                    onChange={(e) => setSecretKey(e.target.value)}
                  />
                </div>
                <div className="form-control">
                  <label className="label"><span className="label-text">Region (optional)</span></label>
                  <input className="input input-bordered w-full" placeholder="us-east-1" value={storage.region} disabled={busy} onChange={(e) => update({ region: e.target.value })} />
                </div>
              </div>
              <div className="flex flex-wrap gap-6">
                <label className="label cursor-pointer justify-start gap-3">
                  <input type="checkbox" className="checkbox checkbox-sm" checked={storage.secure} disabled={busy} onChange={(e) => update({ secure: e.target.checked })} />
                  <span className="label-text">Use HTTPS</span>
                </label>
                <label className="label cursor-pointer justify-start gap-3">
                  <input type="checkbox" className="checkbox checkbox-sm" checked={storage.pathStyle} disabled={busy} onChange={(e) => update({ pathStyle: e.target.checked })} />
                  <span className="label-text">Path-style addressing</span>
                </label>
              </div>
              <p className="text-xs text-base-content/60">
                Credentials are write-only: leave a key blank to keep the stored value. Saving verifies the bucket is reachable.
              </p>
            </div>
          )}

          <div className="card-actions justify-end">
            <button className="btn btn-primary btn-sm" disabled={busy || !phone} onClick={save}>
              Save settings
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
