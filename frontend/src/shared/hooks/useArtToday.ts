import { useEffect, useMemo, useState } from "react";

import { getTodayArtIsoDate, type YearMonth } from "@/shared/lib/dates";

/**
 * Keep the current ART calendar date and month synchronized even when the browser tab
 * or PWA stays open overnight across midnight.
 */
export function useArtToday(): { todayIsoDate: string; currentMonth: YearMonth } {
  const [todayIsoDate, setTodayIsoDate] = useState(() => getTodayArtIsoDate());

  useEffect(() => {
    function syncToday(): void {
      const latest = getTodayArtIsoDate();
      setTodayIsoDate((prev) => (prev === latest ? prev : latest));
    }

    function handleVisibilityChange(): void {
      if (document.visibilityState === "visible") {
        syncToday();
      }
    }

    window.addEventListener("focus", syncToday);
    document.addEventListener("visibilitychange", handleVisibilityChange);
    return () => {
      window.removeEventListener("focus", syncToday);
      document.removeEventListener("visibilitychange", handleVisibilityChange);
    };
  }, []);

  const currentMonth = useMemo<YearMonth>(() => {
    const [yearStr, monthStr] = todayIsoDate.split("-");
    return {
      year: Number.parseInt(yearStr, 10),
      month: Number.parseInt(monthStr, 10),
    };
  }, [todayIsoDate]);

  return { todayIsoDate, currentMonth };
}
