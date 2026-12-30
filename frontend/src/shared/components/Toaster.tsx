import { useSyncExternalStore, type CSSProperties } from "react";
import { Toaster as SonnerToaster } from "sonner";

import { useTheme } from "@/shared/context/theme-context";

const DESKTOP_MEDIA_QUERY = "(min-width: 768px)";
const MOBILE_TOP_OFFSET = { top: "calc(4.25rem + env(safe-area-inset-top))" };

const TOASTER_THEME_STYLE = {
  "--normal-bg": "var(--card)",
  "--normal-text": "var(--foreground)",
  "--normal-border": "var(--border)",
  "--border-radius": "var(--radius)",
} as CSSProperties;

function subscribeDesktopMedia(onStoreChange: () => void): () => void {
  const mediaQuery = window.matchMedia(DESKTOP_MEDIA_QUERY);
  mediaQuery.addEventListener("change", onStoreChange);
  return () => mediaQuery.removeEventListener("change", onStoreChange);
}

function getIsDesktopSnapshot(): boolean {
  return window.matchMedia(DESKTOP_MEDIA_QUERY).matches;
}

export function Toaster() {
  const isDesktop = useSyncExternalStore(subscribeDesktopMedia, getIsDesktopSnapshot, () => true);
  const { resolvedTheme } = useTheme();

  return (
    <SonnerToaster
      theme={resolvedTheme}
      position={isDesktop ? "bottom-right" : "top-center"}
      offset={isDesktop ? "1.5rem" : MOBILE_TOP_OFFSET}
      mobileOffset={MOBILE_TOP_OFFSET}
      duration={3000}
      visibleToasts={3}
      containerAriaLabel="Notificaciones"
      style={TOASTER_THEME_STYLE}
      toastOptions={{
        classNames: {
          toast: "font-sans shadow-md",
          title: "font-medium",
          description: "text-muted-foreground",
          success: "[&_[data-icon]]:text-income",
          error: "[&_[data-icon]]:text-destructive",
          warning: "[&_[data-icon]]:text-warning",
        },
      }}
    />
  );
}
