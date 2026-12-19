import type { ReactNode } from "react";
import { Loader2, type LucideIcon } from "lucide-react";

import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";

interface SegmentedToggleOption<T extends string | number> {
  value: T;
  label: string;
}

interface SegmentedToggleProps<T extends string | number> {
  value: T;
  options: readonly SegmentedToggleOption<T>[];
  ariaLabel?: string;
  onChange: (next: T) => void;
}

export function SegmentedToggle<T extends string | number>({
  value,
  options,
  ariaLabel,
  onChange,
}: SegmentedToggleProps<T>) {
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className="flex shrink-0 items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5"
    >
      {options.map((option) => (
        <Button
          key={String(option.value)}
          type="button"
          size="sm"
          variant={value === option.value ? "default" : "ghost"}
          className="h-7 px-2.5 text-xs"
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </Button>
      ))}
    </div>
  );
}

interface ChartCardProps {
  title: string;
  description: string;
  headerControl?: ReactNode;
  isLoading: boolean;
  loadingLabel: string;
  isError: boolean;
  errorMessage: string;
  isEmpty: boolean;
  emptyIcon: LucideIcon;
  emptyMessage: string;
  children: ReactNode;
}

export function ChartCard({
  title,
  description,
  headerControl,
  isLoading,
  loadingLabel,
  isError,
  errorMessage,
  isEmpty,
  emptyIcon: EmptyIcon,
  emptyMessage,
  children,
}: ChartCardProps) {
  return (
    <Card className="flex h-full flex-col">
      <CardHeader className="flex flex-col gap-2.5 space-y-0 pb-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="space-y-1">
          <CardTitle className="text-base">{title}</CardTitle>
          <CardDescription>{description}</CardDescription>
        </div>
        {headerControl}
      </CardHeader>

      <CardContent className="flex flex-1 flex-col justify-between">
        {isLoading ? (
          <div className="flex h-56 items-center justify-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>{loadingLabel}</span>
          </div>
        ) : isError ? (
          <p className="py-10 text-center text-sm text-destructive">{errorMessage}</p>
        ) : isEmpty ? (
          <div className="flex h-56 flex-col items-center justify-center gap-2 text-center text-muted-foreground">
            <EmptyIcon className="h-8 w-8 opacity-40" aria-hidden="true" />
            <p className="text-sm">{emptyMessage}</p>
          </div>
        ) : (
          children
        )}
      </CardContent>
    </Card>
  );
}

export interface TooltipRow {
  label: string;
  value: string;
  tone?: "primary" | "income" | "expense" | "strong" | "muted";
  divider?: boolean;
}

interface ChartTooltipBoxProps {
  title: string;
  badge?: string;
  rows: readonly TooltipRow[];
  footer?: string;
}

const TONE_CLASS: Record<NonNullable<TooltipRow["tone"]>, string> = {
  primary: "font-medium text-primary",
  income: "font-medium text-income",
  expense: "font-medium text-expense",
  strong: "font-semibold text-foreground",
  muted: "text-[11px] text-muted-foreground",
};

export function ChartTooltipBox({ title, badge, rows, footer }: ChartTooltipBoxProps) {
  return (
    <div className="min-w-48 rounded-lg border border-border bg-card p-3 text-xs shadow-md">
      <div className="mb-2 flex items-baseline justify-between gap-3">
        <p className="font-semibold text-foreground">{title}</p>
        {badge && <span className="font-medium tabular-nums text-primary">{badge}</span>}
      </div>
      <dl className="space-y-1 tabular-nums">
        {rows.map((row) => (
          <div
            key={row.label}
            className={
              row.divider
                ? "mt-1.5 flex items-center justify-between gap-4 border-t border-border pt-1.5"
                : "flex items-center justify-between gap-4"
            }
          >
            <dt className={row.tone === "strong" ? "font-medium text-foreground" : "text-muted-foreground"}>
              {row.label}
            </dt>
            <dd className={row.tone ? TONE_CLASS[row.tone] : undefined}>{row.value}</dd>
          </div>
        ))}
      </dl>
      {footer && (
        <p className="mt-2 border-t border-border pt-1.5 text-[11px] text-muted-foreground">
          {footer}
        </p>
      )}
    </div>
  );
}
