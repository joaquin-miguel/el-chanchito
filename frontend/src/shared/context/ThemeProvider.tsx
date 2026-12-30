import { useCallback, useEffect, useMemo, useState, useSyncExternalStore, type ReactNode } from "react";

import {
  applyResolvedTheme,
  isThemePreference,
  readStoredThemePreference,
  THEME_STORAGE_KEY,
  ThemeContext,
  type ResolvedTheme,
  type ThemePreference,
} from "@/shared/context/theme-context";

const DARK_MEDIA_QUERY = "(prefers-color-scheme: dark)";

function subscribeSystemTheme(onStoreChange: () => void): () => void {
  if (typeof window.matchMedia !== "function") {
    return () => {};
  }
  const mediaQuery = window.matchMedia(DARK_MEDIA_QUERY);
  mediaQuery.addEventListener("change", onStoreChange);
  return () => mediaQuery.removeEventListener("change", onStoreChange);
}

function getSystemThemeSnapshot(): ResolvedTheme {
  if (typeof window.matchMedia !== "function") {
    return "light";
  }
  return window.matchMedia(DARK_MEDIA_QUERY).matches ? "dark" : "light";
}

interface ThemeProviderProps {
  children: ReactNode;
}

/**
 * Manages the device-local `Sistema | Claro | Oscuro` appearance preference, keeping `.dark` and
 * `<meta name="theme-color">` aligned with live OS theme changes when set to `"system"`.
 */
export function ThemeProvider({ children }: ThemeProviderProps) {
  const [preference, setPreferenceState] = useState<ThemePreference>(readStoredThemePreference);
  const systemTheme = useSyncExternalStore<ResolvedTheme>(
    subscribeSystemTheme,
    getSystemThemeSnapshot,
    () => "light",
  );

  const resolvedTheme: ResolvedTheme = preference === "system" ? systemTheme : preference;

  useEffect(() => {
    applyResolvedTheme(resolvedTheme);
  }, [resolvedTheme]);

  // Propagate theme preference changes live across open browser tabs.
  useEffect(() => {
    function handleStorage(event: StorageEvent): void {
      if (event.key !== null && event.key !== THEME_STORAGE_KEY) {
        return;
      }
      setPreferenceState(isThemePreference(event.newValue) ? event.newValue : "system");
    }
    window.addEventListener("storage", handleStorage);
    return () => window.removeEventListener("storage", handleStorage);
  }, []);

  const setPreference = useCallback((next: ThemePreference) => {
    setPreferenceState(next);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, next);
    } catch {
      // Ignore storage errors (e.g. restricted private mode); in-memory preference still applies.
    }
  }, []);

  const value = useMemo(
    () => ({ preference, resolvedTheme, setPreference }),
    [preference, resolvedTheme, setPreference],
  );

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}
