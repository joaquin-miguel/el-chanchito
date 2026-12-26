import type { LucideIcon } from "lucide-react";

import { Card, CardContent } from "@/shared/components/ui/card";
import { cn } from "@/shared/lib/utils";

interface KpiCardProps {
  label: string;
  value: string;
  hint: string;
  icon: LucideIcon;
  valueClassName?: string;
  badge?: string;
  badgeClassName?: string;
  badgeTitle?: string;
  masked?: boolean;
  className?: string;
}

export function KpiCard({
  label,
  value,
  hint,
  icon: Icon,
  valueClassName,
  badge,
  badgeClassName,
  badgeTitle,
  masked = false,
  className,
}: KpiCardProps) {
  return (
    <Card className={cn("min-w-0", className)}>
      <CardContent className="flex min-w-0 flex-col justify-between gap-1.5 p-3 sm:p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="truncate text-xs font-medium text-muted-foreground">{label}</span>
          <div className="flex shrink-0 items-center gap-1.5">
            {badge && (
              <span
                title={badgeTitle}
                className={cn(
                  "rounded-full bg-secondary px-1.5 py-0.5 text-[11px] font-medium tabular-nums text-muted-foreground",
                  badgeClassName,
                )}
              >
                {badge}
              </span>
            )}
            <Icon
              className={cn(
                "h-4 w-4 shrink-0 text-muted-foreground",
                badge && "hidden sm:block",
              )}
              aria-hidden="true"
            />
          </div>
        </div>
        <p
          title={masked ? undefined : value}
          className={cn(
            "truncate text-[15px] font-semibold tracking-tight tabular-nums text-foreground sm:text-xl",
            valueClassName,
          )}
        >
          {masked ? (
            <>
              <span aria-hidden="true">{value}</span>
              <span className="sr-only">Monto oculto</span>
            </>
          ) : (
            value
          )}
        </p>
        <p className="truncate text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  );
}
