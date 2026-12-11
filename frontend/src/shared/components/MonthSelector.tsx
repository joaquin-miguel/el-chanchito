import { ChevronLeft, ChevronRight } from "lucide-react";

import { Button } from "@/shared/components/ui/button";
import {
  formatMonthLabel,
  isAtMaxMovementMonth,
  isAtMinMovementMonth,
  shiftYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import { cn } from "@/shared/lib/utils";

interface MonthSelectorProps {
  selectedMonth: YearMonth;
  todayMonth: YearMonth;
  onChange: (nextMonth: YearMonth) => void;
  /** Place "Mes actual" on the non-anchored side so the prev/next arrows never shift horizontally. */
  todayButtonPosition?: "left" | "right";
  className?: string;
}

export function MonthSelector({
  selectedMonth,
  todayMonth,
  onChange,
  todayButtonPosition = "right",
  className,
}: MonthSelectorProps) {
  const isCurrentMonth =
    selectedMonth.year === todayMonth.year && selectedMonth.month === todayMonth.month;
  const monthLabel = formatMonthLabel(selectedMonth);
  const atMinMonth = isAtMinMovementMonth(selectedMonth);
  const atMaxMonth = isAtMaxMovementMonth(selectedMonth);

  const todayButton = !isCurrentMonth ? (
    <Button
      type="button"
      variant="outline"
      size="sm"
      onClick={() => onChange(todayMonth)}
    >
      Mes actual
    </Button>
  ) : null;

  return (
    <div className={cn("flex flex-wrap items-center gap-2", className)}>
      {todayButtonPosition === "left" && todayButton}

      <div className="flex shrink-0 items-center rounded-lg border border-border bg-card p-1 shadow-xs">
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          aria-label="Mes anterior"
          disabled={atMinMonth}
          onClick={() => onChange(shiftYearMonth(selectedMonth, -1))}
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        </Button>
        <span className="min-w-36 px-2 text-center text-sm font-medium text-foreground">
          {monthLabel}
        </span>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="h-8 w-8"
          aria-label="Mes siguiente"
          disabled={atMaxMonth}
          onClick={() => onChange(shiftYearMonth(selectedMonth, 1))}
        >
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </Button>
      </div>

      {todayButtonPosition === "right" && todayButton}
    </div>
  );
}
