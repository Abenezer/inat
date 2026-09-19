import * as path from "node:path";
import { fileURLToPath } from "node:url";
import { readFileSync } from "node:fs";
import { defineConfig } from "@rspack/cli";
import { rspack } from "@rspack/core";
import { ReactRefreshRspackPlugin } from "@rspack/plugin-react-refresh";
import { ModuleFederationPlugin } from "@module-federation/enhanced/rspack";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const isDev = process.env.NODE_ENV === "development";
const API_ORIGIN = process.env.INAT_API_ORIGIN || "http://localhost:8000";

// truAuth sign-in page ("Redirect-based login" in truauth/docs/integration.md).
// Baked into the review/admin bundles at build time — see api.ts.
// The dev server runs from web/, so also pick INAT_AUTH_URL(/INAT_AUTH_API_URL)
// up from the repo-root .env.
function rootEnv(name: string): string | undefined {
  if (process.env[name]) return process.env[name];
  try {
    const env = readFileSync(path.resolve(__dirname, "..", ".env"), "utf8");
    const line = env
      .split("\n")
      .find((l) => l.startsWith(`${name}=`) && !l.trim().startsWith("#"));
    return line?.slice(name.length + 1).trim();
  } catch {
    return undefined;
  }
}
const AUTH_URL =
  rootEnv("INAT_AUTH_URL") || rootEnv("INAT_AUTH_API_URL") || "https://iam.truwrk.com";

const targets = ["chrome >= 87", "edge >= 88", "firefox >= 78", "safari >= 14"];

// Separate MF remotes, one per surface. INAT_APP picks one ("review" |
// "admin"); unset builds/serves both. Each remote owns its subpath
// (/review, /admin) so Caddy can proxy them independently and a future
// host can consume remoteEntry.js from either.
const ALL_APPS = ["review", "admin"] as const;
type App = (typeof ALL_APPS)[number];

const selected = process.env.INAT_APP;
const APPS: readonly App[] = selected
  ? [(selected as App)]
  : ALL_APPS;

const PORTS: Record<App, number> = {
  // 8092 is reserved for the todo-app remote (see /etc/caddy/Caddyfile shell plan)
  review: 8093,
  admin: 8094,
};

const MF_NAMES: Record<App, string> = {
  review: "inat_review",
  admin: "inat_admin",
};

const EXPOSES: Record<App, Record<string, string>> = {
  review: { "./ReviewApp": "./src/review/App.tsx" },
  admin: { "./AdminApp": "./src/admin/App.tsx" },
};

function makeConfig(app: App) {
  const name = MF_NAMES[app];
  return {
    name,
    context: __dirname,
    entry: {
      main: `./src/${app}/index.tsx`,
    },
    resolve: {
      extensions: ["...", ".ts", ".tsx", ".jsx"],
      alias: {
        "@": path.resolve(__dirname, "src"),
      },
    },
    output: {
      uniqueName: name,
      publicPath: `/${app}/`,
      path: path.resolve(__dirname, "dist", app),
      // Content-hash the entry assets so a deploy never leaves a browser
      // running a stale bundle (remoteEntry.js stays fixed — it is the
      // module-federation entry a host loads by name).
      filename: "[name].[contenthash:8].js",
      cssFilename: "[name].[contenthash:8].css",
    },
    experiments: {
      css: true,
    },
    module: {
      rules: [
        {
          test: /\.css$/,
          use: ["postcss-loader"],
          type: "css",
        },
        {
          test: /\.(jsx?|tsx?)$/,
          use: [
            {
              loader: "builtin:swc-loader",
              options: {
                jsc: {
                  parser: { syntax: "typescript", tsx: true },
                  transform: {
                    react: {
                      runtime: "automatic",
                      development: isDev,
                      refresh: isDev,
                    },
                  },
                },
                env: { targets },
              },
            },
          ],
        },
      ],
    },
    plugins: [
      new rspack.DefinePlugin({
        "process.env.INAT_AUTH_URL": JSON.stringify(AUTH_URL),
      }),
      new rspack.HtmlRspackPlugin({ template: `./${app}.html`, publicPath: `/${app}/` }),
      new ModuleFederationPlugin({
        name,
        filename: "remoteEntry.js",
        exposes: EXPOSES[app],
        shared: {
          react: { singleton: true, eager: true, requiredVersion: false },
          "react-dom": { singleton: true, eager: true, requiredVersion: false },
          "react-router-dom": { singleton: true, eager: true, requiredVersion: false },
        },
      }),
      isDev ? new ReactRefreshRspackPlugin() : null,
    ].filter(Boolean),
    devServer: {
      port: PORTS[app],
      allowedHosts: [".truwrk.lo"],
      // One HMR socket per app so Caddy can proxy them independently.
      webSocketServer: { options: { path: app === "review" ? "/ws" : "/admin-ws" } },
      // The dev server bakes its own port into the HMR client, which breaks the
      // wss socket when accessed through Caddy (https://inat.truwrk.lo). Pin the
      // socket to the Caddy domain, like Efoy's accounting-ui does. Direct
      // localhost access still works; HMR just requires Caddy to be running.
      client: {
        webSocketURL: {
          hostname: "inat.truwrk.lo",
          pathname: app === "review" ? "/ws" : "/admin-ws",
          protocol: "wss",
          port: 443,
        },
      },
      historyApiFallback: { index: `/${app}/` },
      watchFiles: [path.resolve(__dirname, "src")],
      proxy: [
        {
          // API only. /review/... and /admin/... stay on the dev servers
          // (historyApiFallback) so each SPA owns its subpath; the APIs live
          // under /v1/*.
          context: ["/v1"],
          target: API_ORIGIN,
          changeOrigin: true,
        },
      ],
    },
    optimization: {
      minimizer: [
        new rspack.SwcJsMinimizerRspackPlugin(),
        new rspack.LightningCssMinimizerRspackPlugin({
          minimizerOptions: { targets },
        }),
      ],
    },
  };
}

export default defineConfig([...APPS.map(makeConfig)]);
