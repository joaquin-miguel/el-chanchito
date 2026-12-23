import { createContext, useContext } from "react";

import type { YearMonth } from "@/shared/lib/dates";

export interface SelectedMonthContextValue {
  selectedMonth: YearMonth;
  setSelectedMonth: (nextMonth: YearMonth) => void;
}

export const SelectedMonthContext = createContext<SelectedMonthContextValue | null>(null);

export function useSelectedMonth(): SelectedMonthContextValue {
  const ctx = useContext(SelectedMonthContext);
  if (!ctx) {
    throw new Error("useSelectedMonth must be used within a SelectedMonthProvider.");
  }
  return ctx;
}
