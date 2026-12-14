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
  className,
}: KpiCardProps) {
  return (
    <Card className={className}>
      <CardContent className="flex flex-col justify-between gap-1.5 p-4">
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
            <Icon className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
          </div>
        </div>
        <p
          className={cn(
            "text-xl font-semibold tracking-tight tabular-nums text-foreground",
            valueClassName,
          )}
        >
          {value}
        </p>
        <p className="truncate text-xs text-muted-foreground">{hint}</p>
      </CardContent>
    </Card>
  );
}
