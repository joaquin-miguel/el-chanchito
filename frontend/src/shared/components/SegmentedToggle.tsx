import { Button } from "@/shared/components/ui/button";
import { cn } from "@/shared/lib/utils";

export interface SegmentedToggleOption<T extends string | number> {
  value: T;
  label: string;
}

interface SegmentedToggleProps<T extends string | number> {
  value: T;
  options: readonly SegmentedToggleOption<T>[];
  ariaLabel?: string;
  size?: "compact" | "default";
  fullWidth?: boolean;
  disabled?: boolean;
  className?: string;
  onChange: (next: T) => void;
}

export function SegmentedToggle<T extends string | number>({
  value,
  options,
  ariaLabel,
  size = "compact",
  fullWidth = false,
  disabled = false,
  className,
  onChange,
}: SegmentedToggleProps<T>) {
  return (
    <div
      role="group"
      aria-label={ariaLabel}
      className={cn(
        "inline-flex shrink-0 items-center gap-1 rounded-lg border border-border bg-secondary/50 p-0.5",
        fullWidth && "flex w-full",
        className,
      )}
    >
      {options.map((option) => (
        <Button
          key={String(option.value)}
          type="button"
          size="sm"
          variant={value === option.value ? "default" : "ghost"}
          aria-pressed={value === option.value}
          disabled={disabled}
          className={cn(
            size === "compact" ? "h-7 px-2.5 text-xs" : "h-9 px-3 text-xs sm:h-8",
            fullWidth && "flex-1",
          )}
          onClick={() => onChange(option.value)}
        >
          {option.label}
        </Button>
      ))}
    </div>
  );
}
