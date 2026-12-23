import { useCallback, useMemo, useState, type ReactNode } from "react";

import { SelectedMonthContext } from "@/shared/context/selected-month-context";
import { useArtToday } from "@/shared/hooks/useArtToday";
import type { YearMonth } from "@/shared/lib/dates";

interface SelectedMonthProviderProps {
  children: ReactNode;
}

/**
 * Shares the selected consultation month in session memory across Movimientos,
 * Tarjetas y fijos, and Análisis. Stores `null` when aligned with the current ART month
 * so an overnight month rollover advances automatically.
 */
export function SelectedMonthProvider({ children }: SelectedMonthProviderProps) {
  const { currentMonth } = useArtToday();
  const [customMonth, setCustomMonth] = useState<YearMonth | null>(null);

  const selectedMonth = customMonth ?? currentMonth;

  const setSelectedMonth = useCallback(
    (nextMonth: YearMonth) => {
      const isCurrent =
        nextMonth.year === currentMonth.year && nextMonth.month === currentMonth.month;
      setCustomMonth(isCurrent ? null : nextMonth);
    },
    [currentMonth.month, currentMonth.year],
  );

  const value = useMemo(
    () => ({ selectedMonth, setSelectedMonth }),
    [selectedMonth, setSelectedMonth],
  );

  return <SelectedMonthContext.Provider value={value}>{children}</SelectedMonthContext.Provider>;
}
