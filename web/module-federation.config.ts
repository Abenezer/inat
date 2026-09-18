import type { ModuleFederationPlugin } from "@module-federation/enhanced/rspack";

export type MfConfig = ConstructorParameters<typeof ModuleFederationPlugin>[0];

// Per-app Module Federation configs, re-exported for a future host.
// Each app is an independent remote owning its subpath:
//   inat_review → /review/remoteEntry.js exposes ./ReviewApp
//   inat_admin  → /admin/remoteEntry.js  exposes ./AdminApp
// (The actual plugin instances live in rspack.config.ts; this file only
// documents the contract so the host can be built later without digging
// through the build config.)

export const reviewMfConfig = {
  name: "inat_review",
  filename: "remoteEntry.js",
  exposes: {
    "./ReviewApp": "./src/review/App.tsx",
  },
} satisfies MfConfig;

export const adminMfConfig = {
  name: "inat_admin",
  filename: "remoteEntry.js",
  exposes: {
    "./AdminApp": "./src/admin/App.tsx",
  },
} satisfies MfConfig;

// Legacy default export (review) for any existing consumer referencing it.
export const mfConfig = reviewMfConfig;
