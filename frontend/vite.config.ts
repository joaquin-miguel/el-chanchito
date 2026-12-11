import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, loadEnv } from "vite";

const DEFAULT_DEV_API_TARGET = "http://127.0.0.1:8000";
const DEFAULT_DEV_SERVER_PORT = 5173;

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");
  const apiTarget = env.VITE_DEV_API_TARGET || DEFAULT_DEV_API_TARGET;

  return {
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: {
        "@": path.resolve(import.meta.dirname, "./src"),
      },
    },
    server: {
      port: DEFAULT_DEV_SERVER_PORT,
      proxy: {
        // Mirror the production Nginx `/api` reverse proxy so HttpOnly SameSite=Lax cookies stay same-origin in dev.
        "/api": {
          target: apiTarget,
          changeOrigin: true,
        },
      },
    },
  };
});
