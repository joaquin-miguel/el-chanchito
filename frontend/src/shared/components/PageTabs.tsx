import { useEffect, useRef, type KeyboardEvent, type ReactNode } from "react";
import type { LucideIcon } from "lucide-react";

import { cn } from "@/shared/lib/utils";

export interface PageTabItem<T extends string> {
  value: T;
  label: string;
  mobileLabel?: string;
  icon?: LucideIcon;
  count?: number;
}

function getPageTabIds(idPrefix: string, value: string) {
  return {
    tabId: `${idPrefix}-tab-${value}`,
    panelId: `${idPrefix}-panel-${value}`,
  };
}

interface PageTabPanelProps {
  idPrefix: string;
  value: string;
  className?: string;
  children: ReactNode;
}

export function PageTabPanel({ idPrefix, value, className, children }: PageTabPanelProps) {
  const { tabId, panelId } = getPageTabIds(idPrefix, value);
  return (
    <div role="tabpanel" id={panelId} aria-labelledby={tabId} className={className}>
      {children}
    </div>
  );
}

interface PageTabsProps<T extends string> {
  tabs: readonly PageTabItem<T>[];
  value: T;
  onChange: (next: T) => void;
  ariaLabel: string;
  idPrefix: string;
  className?: string;
}

export function PageTabs<T extends string>({
  tabs,
  value,
  onChange,
  ariaLabel,
  idPrefix,
  className,
}: PageTabsProps<T>) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const tabRefs = useRef<Partial<Record<T, HTMLButtonElement | null>>>({});

  // Keep the active tab visible inside narrow horizontal containers without scrolling the window.
  useEffect(() => {
    const container = containerRef.current;
    const activeButton = tabRefs.current[value];
    if (!container || !activeButton) return;
    const containerRect = container.getBoundingClientRect();
    const buttonRect = activeButton.getBoundingClientRect();
    if (buttonRect.left < containerRect.left) {
      container.scrollLeft -= containerRect.left - buttonRect.left;
    } else if (buttonRect.right > containerRect.right) {
      container.scrollLeft += buttonRect.right - containerRect.right;
    }
  }, [value]);

  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentIndex: number): void {
    let targetIndex: number | null = null;
    if (event.key === "ArrowRight") {
      targetIndex = (currentIndex + 1) % tabs.length;
    } else if (event.key === "ArrowLeft") {
      targetIndex = (currentIndex - 1 + tabs.length) % tabs.length;
    } else if (event.key === "Home") {
      targetIndex = 0;
    } else if (event.key === "End") {
      targetIndex = tabs.length - 1;
    }

    if (targetIndex === null) return;
    event.preventDefault();
    const targetTab = tabs[targetIndex].value;
    onChange(targetTab);
    tabRefs.current[targetTab]?.focus();
  }

  return (
    <div ref={containerRef} className={cn("overflow-x-auto", className)}>
      <div
        role="tablist"
        aria-label={ariaLabel}
        className="flex w-max min-w-full gap-1 border-b border-border"
      >
        {tabs.map(({ value: tabValue, label, mobileLabel, icon: Icon, count }, index) => {
          const isSelected = tabValue === value;
          const { tabId, panelId } = getPageTabIds(idPrefix, tabValue);

          return (
            <button
              key={tabValue}
              ref={(element) => {
                tabRefs.current[tabValue] = element;
              }}
              type="button"
              role="tab"
              id={tabId}
              aria-selected={isSelected}
              aria-controls={panelId}
              tabIndex={isSelected ? 0 : -1}
              onClick={() => onChange(tabValue)}
              onKeyDown={(event) => handleKeyDown(event, index)}
              className={cn(
                "-mb-px inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset sm:px-4",
                isSelected
                  ? "border-primary text-foreground"
                  : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
              )}
            >
              {Icon && <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />}
              {mobileLabel ? (
                <>
                  <span className="sm:hidden">{mobileLabel}</span>
                  <span className="hidden sm:inline">{label}</span>
                </>
              ) : (
                <span>{label}</span>
              )}
              {count !== undefined && (
                <span className="text-xs font-normal tabular-nums text-muted-foreground">
                  ({count})
                </span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}
