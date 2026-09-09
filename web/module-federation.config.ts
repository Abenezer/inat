import { ModuleFederationPlugin } from "@module-federation/enhanced/rspack";

export type MfConfig = ConstructorParameters<typeof ModuleFederationPlugin>[0];

export const mfConfig: MfConfig = {
  name: "inat",
  filename: "remoteEntry.js",
  exposes: {
    "./InatApp": "./src/App.tsx",
  },
  shared: {
    react: { singleton: true, eager: true, requiredVersion: false },
    "react-dom": { singleton: true, eager: true, requiredVersion: false },
    "react-router-dom": { singleton: true, eager: true, requiredVersion: false },
  },
};