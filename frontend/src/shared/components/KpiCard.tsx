import type { LucideIcon } from "lucide-react";

import { Card, CardContent } from "@/shared/components/ui/card";
import { cn } from "@/shared/lib/utils";

interface KpiCardProps {
  label: string;
  value: string;
  hint: string;
  icon: LucideIcon;
  valueClassName?: string;
  className?: string;
}

export function KpiCard({ label, value, hint, icon: Icon, valueClassName, className }: KpiCardProps) {
  return (
    <Card className={className}>
      <CardContent className="flex flex-col justify-between gap-1.5 p-4">
        <div className="flex items-center justify-between gap-2">
          <span className="text-xs font-medium text-muted-foreground">{label}</span>
          <Icon className="h-4 w-4 shrink-0 text-muted-foreground" aria-hidden="true" />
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
