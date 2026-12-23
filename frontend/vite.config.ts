import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";
import { VitePWA } from "vite-plugin-pwa";

const DEFAULT_DEV_API_TARGET = "http://127.0.0.1:8000";
const DEFAULT_DEV_SERVER_PORT = 5173;
// Match --accent (#ffe0eb) and --background (#fdfafb) OKLCH tokens in src/index.css.
const PWA_THEME_COLOR = "#ffe0eb";
const PWA_BACKGROUND_COLOR = "#fdfafb";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiTarget = env.VITE_DEV_API_TARGET || DEFAULT_DEV_API_TARGET;

  // Mirror the production Nginx `/api` reverse proxy so HttpOnly SameSite=Lax cookies stay same-origin.
  const apiProxy = {
    "/api": {
      target: apiTarget,
      changeOrigin: true,
    },
  };

  return {
    plugins: [
      react(),
      tailwindcss(),
      VitePWA({
        registerType: "autoUpdate",
        includeAssets: [
          "favicon-32x32.png",
          "favicon-64x64.png",
          "favicon.png",
          "apple-touch-icon.png",
          "logo-chanchito.png",
        ],
        manifest: {
          name: "el-chanchito — Finanzas personales",
          short_name: "el-chanchito",
          description: "Gestor personal de finanzas, gastos diarios, cuotas y viajes.",
          lang: "es-AR",
          start_url: "/",
          scope: "/",
          display: "standalone",
          theme_color: PWA_THEME_COLOR,
          background_color: PWA_BACKGROUND_COLOR,
          icons: [
            {
              src: "/icons/pwa-192x192.png",
              sizes: "192x192",
              type: "image/png",
              purpose: "any",
            },
            {
              src: "/icons/pwa-512x512.png",
              sizes: "512x512",
              type: "image/png",
              purpose: "any",
            },
            {
              src: "/icons/pwa-maskable-512x512.png",
              sizes: "512x512",
              type: "image/png",
              purpose: "maskable",
            },
          ],
          shortcuts: [
            {
              name: "Carga rápida de gasto",
              short_name: "Carga rápida",
              description: "Registrar un gasto variable en segundos",
              url: "/?quick=1",
              icons: [
                {
                  src: "/icons/pwa-192x192.png",
                  sizes: "192x192",
                  type: "image/png",
                },
              ],
            },
          ],
        },
        workbox: {
          cleanupOutdatedCaches: true,
          // Icons from `includeAssets` and `manifest.icons` are added automatically without duplicates.
          globPatterns: ["**/*.{js,css,html,woff2}"],
          navigateFallback: "/index.html",
          navigateFallbackDenylist: [
            /^\/api(\/|$)/,
            /^\/health$/,
            /^\/live$/,
            /^\/docs/,
            /^\/redoc/,
            /^\/openapi\.json$/,
          ],
          // Security: never cache API responses (financial data or auth sessions) in Cache Storage.
          runtimeCaching: [
            {
              urlPattern: ({ url }) =>
                url.pathname.startsWith("/api/") ||
                url.pathname === "/health" ||
                url.pathname === "/live",
              handler: "NetworkOnly",
            },
          ],
        },
      }),
    ],
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "./src"),
      },
    },
    build: {
      rolldownOptions: {
        output: {
          // Split stable runtime vendors for immutable caching across deploys while keeping
          // Recharts/D3 strictly out of the initial entry (loaded on demand by /analytics).
          codeSplitting: {
            groups: [
              {
                name: "vendor-react",
                test: /[\\/]node_modules[\\/](react|react-dom|react-router|react-router-dom|scheduler)[\\/]/,
                priority: 40,
              },
              {
                name: "vendor-query",
                test: /[\\/]node_modules[\\/](@tanstack|openapi-fetch)[\\/]/,
                priority: 30,
              },
              {
                name: "vendor-ui",
                // Exclude `lucide-react` so route-only icons stay in their lazy chunks and
                // icon edits never invalidate this immutable Radix/CSS vendor chunk.
                test: /[\\/]node_modules[\\/](@radix-ui|class-variance-authority|clsx|tailwind-merge|sonner)[\\/]/,
                priority: 20,
              },
              {
                name: "vendor-charts",
                // Imported exclusively by lazy `AnalyticsPage`: stays off the initial entry
                // while caching independently from Analytics UI changes across deploys.
                test: /[\\/]node_modules[\\/](recharts|victory-vendor|d3-[^\\/]+|internmap|@reduxjs|redux|react-redux|reselect|immer|es-toolkit|decimal\.js-light|eventemitter3|tiny-invariant|use-sync-external-store|react-is)[\\/]/,
                priority: 10,
              },
            ],
          },
        },
      },
    },
    server: {
      port: DEFAULT_DEV_SERVER_PORT,
      proxy: apiProxy,
    },
    preview: {
      proxy: apiProxy,
    },
  };
});
