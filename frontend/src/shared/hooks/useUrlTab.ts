import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";

interface UseUrlTabOptions<T extends string> {
  defaultTab: T;
  parseTab: (rawTab: string | null, hash: string) => T;
  legacyHashToClear?: string;
  onTabChange?: () => void;
}

function buildCanonicalSearch<T extends string>(
  currentSearch: string,
  targetTab: T,
  defaultTab: T,
): string {
  const nextParams = new URLSearchParams(currentSearch);
  if (targetTab === defaultTab) {
    nextParams.delete("tab");
  } else {
    nextParams.set("tab", targetTab);
  }
  const serialized = nextParams.toString();
  return serialized ? `?${serialized}` : "";
}

/**
 * Synchronize a page's active tab with the `?tab=` URL query parameter, canonicalizing
 * default/unknown values and optional legacy hash anchors in place.
 */
export function useUrlTab<T extends string>({
  defaultTab,
  parseTab,
  legacyHashToClear,
  onTabChange,
}: UseUrlTabOptions<T>) {
  const location = useLocation();
  const navigate = useNavigate();

  const rawTabParam = new URLSearchParams(location.search).get("tab");
  const activeTab = parseTab(rawTabParam, location.hash);
  const expectedTabParam = activeTab === defaultTab ? null : activeTab;
  const hasLegacyHash = legacyHashToClear !== undefined && location.hash === legacyHashToClear;
  const needsUrlNormalization = rawTabParam !== expectedTabParam || hasLegacyHash;

  useEffect(() => {
    if (!needsUrlNormalization) return;
    navigate(
      {
        pathname: location.pathname,
        search: buildCanonicalSearch(location.search, activeTab, defaultTab),
        hash: hasLegacyHash ? "" : location.hash,
      },
      { replace: true },
    );
  }, [
    activeTab,
    defaultTab,
    hasLegacyHash,
    location.hash,
    location.pathname,
    location.search,
    navigate,
    needsUrlNormalization,
  ]);

  function setActiveTab(nextTab: T): void {
    onTabChange?.();
    if (nextTab === activeTab && !needsUrlNormalization && !location.hash) return;
    navigate(
      {
        pathname: location.pathname,
        search: buildCanonicalSearch(location.search, nextTab, defaultTab),
        hash: "",
      },
      { replace: true },
    );
  }

  return { activeTab, setActiveTab };
}
