import { Link, Navigate, Route, Routes, useLocation } from "react-router-dom";
import { ConnectorsPage } from "./pages/ConnectorsPage";
import { TypesPage } from "./pages/TypesPage";
import { SettingsPage } from "./pages/SettingsPage";
import { AuditLookupPage } from "./pages/AuditLookupPage";

const NAV = [
  { to: "/connectors", label: "Connectors" },
  { to: "/types", label: "Document types" },
  { to: "/settings", label: "Settings" },
  { to: "/audit", label: "Audit lookup" },
];

export default function App() {
  const { pathname } = useLocation();
  return (
    <div className="min-h-screen bg-base-200">
      <div className="navbar bg-base-100 shadow">
        <div className="flex-1">
          <Link to="/" className="text-lg font-bold px-2">
            in@ admin
          </Link>
        </div>
        <div className="flex-none hidden sm:flex gap-1">
          {NAV.map((item) => (
            <Link
              key={item.to}
              to={item.to}
              className={`btn btn-ghost btn-sm ${pathname.startsWith(item.to) ? "btn-active" : ""}`}
            >
              {item.label}
            </Link>
          ))}
        </div>
      </div>

      <div className="sm:hidden bg-base-100 border-t border-base-300 px-4 py-2 flex gap-2 overflow-x-auto">
        {NAV.map((item) => (
          <Link
            key={item.to}
            to={item.to}
            className={`btn btn-ghost btn-sm ${pathname.startsWith(item.to) ? "btn-active" : ""}`}
          >
            {item.label}
          </Link>
        ))}
      </div>

      <div className="max-w-5xl mx-auto p-4">
        <Routes>
          <Route path="/" element={<AdminHome />} />
          <Route path="/connectors" element={<ConnectorsPage />} />
          <Route path="/types" element={<TypesPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/audit" element={<AuditLookupPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </div>
    </div>
  );
}

function AdminHome() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
      {[
        { to: "/connectors", title: "Connectors", body: "Webhook targets per document type: URL, API key, enabled flag." },
        { to: "/types", title: "Document types", body: "System types plus custom types with field-list schemas." },
        { to: "/settings", title: "Settings", body: "notificationPhone, business context, and per-tenant S3 storage for this tenant." },
        { to: "/audit", title: "Audit lookup", body: "Per-document audit trail by document ID." },
      ].map((card) => (
        <Link key={card.to} to={card.to} className="card bg-base-100 shadow hover:shadow-lg">
          <div className="card-body">
            <h2 className="card-title text-base">{card.title}</h2>
            <p className="text-sm text-base-content/60">{card.body}</p>
          </div>
        </Link>
      ))}
    </div>
  );
}
