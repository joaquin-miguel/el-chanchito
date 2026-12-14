import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "@/app/App";
import "@/index.css";

const CHUNK_RELOAD_GUARD_KEY = "chanchito:chunk-reload-at";
const CHUNK_RELOAD_COOLDOWN_MS = 30_000;

// When an auto-updated Service Worker evicts older lazy chunks mid-session, reload once to sync bundles.
window.addEventListener("vite:preloadError", (event) => {
  try {
    const lastAttemptRaw = window.sessionStorage.getItem(CHUNK_RELOAD_GUARD_KEY);
    const lastAttempt = lastAttemptRaw ? Number(lastAttemptRaw) : 0;
    if (Number.isFinite(lastAttempt) && Date.now() - lastAttempt < CHUNK_RELOAD_COOLDOWN_MS) {
      return;
    }
    window.sessionStorage.setItem(CHUNK_RELOAD_GUARD_KEY, String(Date.now()));
  } catch {
    return;
  }

  event.preventDefault();
  window.location.reload();
});

const rootElement = document.getElementById("root");
if (!rootElement) {
  throw new Error("Root container #root not found in index.html.");
}

createRoot(rootElement).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
