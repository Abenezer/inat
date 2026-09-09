import * as path from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@rspack/cli";
import { rspack } from "@rspack/core";
import { ReactRefreshRspackPlugin } from "@rspack/plugin-react-refresh";
import { ModuleFederationPlugin } from "@module-federation/enhanced/rspack";
import { mfConfig } from "./module-federation.config";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

const isDev = process.env.NODE_ENV === "development";
const API_ORIGIN = process.env.INAT_API_ORIGIN || "http://localhost:8000";

const targets = ["chrome >= 87", "edge >= 88", "firefox >= 78", "safari >= 14"];

export default defineConfig({
  context: __dirname,
  entry: {
    main: "./src/index.tsx",
  },
  resolve: {
    extensions: ["...", ".ts", ".tsx", ".jsx"],
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
  },
  output: {
    uniqueName: "inat",
    publicPath: "auto",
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
    new rspack.HtmlRspackPlugin({ template: "./index.html", publicPath: "/" }),
    new ModuleFederationPlugin(mfConfig),
    isDev ? new ReactRefreshRspackPlugin() : null,
  ].filter(Boolean),
  devServer: {
    // 8092 is reserved for the todo-app remote (see /etc/caddy/Caddyfile shell plan)
    port: 8093,
    allowedHosts: [".truwrk.lo"],
    // The dev server bakes its own port into the HMR client, which breaks the
    // wss socket when accessed through Caddy (https://inat.truwrk.lo). Pin the
    // socket to the Caddy domain, like Efoy's accounting-ui does. Direct
    // localhost access still works; HMR just requires Caddy to be running.
    client: {
      webSocketURL: {
        hostname: "inat.truwrk.lo",
        pathname: "/ws",
        protocol: "wss",
        port: 443,
      },
    },
    historyApiFallback: true,
    watchFiles: [path.resolve(__dirname, "src")],
    proxy: [
      {
        // API only. /review/{id} stays on the dev server (historyApiFallback)
        // so the SPA page owns that path; the review API lives under /v1/review.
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
});