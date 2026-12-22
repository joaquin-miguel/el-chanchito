import { useEffect, useRef, type KeyboardEvent } from "react";
import { CreditCard, SlidersHorizontal, Tags, Target, type LucideIcon } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

import { BudgetsManagerCard } from "@/features/budgets/BudgetsManagerCard";
import { CategoriesManagerCard } from "@/features/categories/CategoriesManagerCard";
import { PaymentMethodsManagerCard } from "@/features/payment-methods/PaymentMethodsManagerCard";
import { RatesOverviewCard } from "@/features/rates/RatesOverviewCard";
import { AlertRulesCard } from "@/features/settings/AlertRulesCard";
import { ReferenceDollarCard } from "@/features/settings/ReferenceDollarCard";
import type { SettingsTab } from "@/features/settings/routes";
import { cn } from "@/shared/lib/utils";

const SETTINGS_TABS: readonly { value: SettingsTab; label: string; icon: LucideIcon }[] = [
  { value: "general", label: "General", icon: SlidersHorizontal },
  { value: "budgets", label: "Presupuestos", icon: Target },
  { value: "categories", label: "Categorías", icon: Tags },
  { value: "payment-methods", label: "Medios de pago", icon: CreditCard },
];

const LEGACY_BUDGETS_HASH = "#presupuestos";

function parseSettingsTab(tabParam: string | null, hash: string): SettingsTab {
  switch (tabParam) {
    case "general":
    case "budgets":
    case "categories":
    case "payment-methods":
      return tabParam;
    default:
      // Preserve legacy `/settings#presupuestos` deep-links after migrating to `?tab=budgets`.
      return hash === LEGACY_BUDGETS_HASH ? "budgets" : "general";
  }
}

function buildCanonicalSearch(currentSearch: string, targetTab: SettingsTab): string {
  const nextParams = new URLSearchParams(currentSearch);
  if (targetTab === "general") {
    nextParams.delete("tab");
  } else {
    nextParams.set("tab", targetTab);
  }
  const serialized = nextParams.toString();
  return serialized ? `?${serialized}` : "";
}

export function SettingsPage() {
  const location = useLocation();
  const navigate = useNavigate();
  const tabListContainerRef = useRef<HTMLDivElement | null>(null);
  const tabRefs = useRef<Partial<Record<SettingsTab, HTMLButtonElement | null>>>({});

  const rawTabParam = new URLSearchParams(location.search).get("tab");
  const activeTab = parseSettingsTab(rawTabParam, location.hash);
  const expectedTabParam = activeTab === "general" ? null : activeTab;
  const needsUrlNormalization =
    rawTabParam !== expectedTabParam || location.hash === LEGACY_BUDGETS_HASH;

  // Canonicalize legacy `#presupuestos`, `?tab=general`, or unknown `?tab=` values once in place.
  useEffect(() => {
    if (!needsUrlNormalization) return;
    navigate(
      {
        pathname: location.pathname,
        search: buildCanonicalSearch(location.search, activeTab),
        hash: location.hash === LEGACY_BUDGETS_HASH ? "" : location.hash,
      },
      { replace: true },
    );
  }, [activeTab, location.hash, location.pathname, location.search, navigate, needsUrlNormalization]);

  // Keep the active tab visible inside narrow horizontal containers without scrolling the window.
  useEffect(() => {
    const container = tabListContainerRef.current;
    const activeButton = tabRefs.current[activeTab];
    if (!container || !activeButton) return;
    const containerRect = container.getBoundingClientRect();
    const buttonRect = activeButton.getBoundingClientRect();
    if (buttonRect.left < containerRect.left) {
      container.scrollLeft -= containerRect.left - buttonRect.left;
    } else if (buttonRect.right > containerRect.right) {
      container.scrollLeft += buttonRect.right - containerRect.right;
    }
  }, [activeTab]);

  function handleTabChange(nextTab: SettingsTab): void {
    if (nextTab === activeTab && !needsUrlNormalization && !location.hash) return;
    navigate(
      {
        pathname: location.pathname,
        search: buildCanonicalSearch(location.search, nextTab),
        hash: "",
      },
      { replace: true },
    );
  }

  function handleTabKeyDown(event: KeyboardEvent<HTMLButtonElement>, currentIndex: number): void {
    let targetIndex: number | null = null;
    if (event.key === "ArrowRight") {
      targetIndex = (currentIndex + 1) % SETTINGS_TABS.length;
    } else if (event.key === "ArrowLeft") {
      targetIndex = (currentIndex - 1 + SETTINGS_TABS.length) % SETTINGS_TABS.length;
    } else if (event.key === "Home") {
      targetIndex = 0;
    } else if (event.key === "End") {
      targetIndex = SETTINGS_TABS.length - 1;
    }

    if (targetIndex === null) return;
    event.preventDefault();
    const targetTab = SETTINGS_TABS[targetIndex].value;
    handleTabChange(targetTab);
    tabRefs.current[targetTab]?.focus();
  }

  return (
    <section className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Configuración</h1>
        <p className="text-sm text-muted-foreground">
          Preferencias generales, presupuestos, categorías y medios de pago.
        </p>
      </header>

      <div ref={tabListContainerRef} className="overflow-x-auto">
        <div
          role="tablist"
          aria-label="Secciones de configuración"
          className="flex w-max min-w-full gap-1 border-b border-border"
        >
          {SETTINGS_TABS.map(({ value, label, icon: Icon }, index) => {
            const isSelected = activeTab === value;
            return (
              <button
                key={value}
                ref={(element) => {
                  tabRefs.current[value] = element;
                }}
                type="button"
                role="tab"
                id={`settings-tab-${value}`}
                aria-selected={isSelected}
                aria-controls={`settings-panel-${value}`}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => handleTabChange(value)}
                onKeyDown={(event) => handleTabKeyDown(event, index)}
                className={cn(
                  "-mb-px inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap border-b-2 px-3.5 py-2.5 text-sm font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset sm:px-4",
                  isSelected
                    ? "border-primary text-foreground"
                    : "border-transparent text-muted-foreground hover:border-border hover:text-foreground",
                )}
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div
        role="tabpanel"
        id={`settings-panel-${activeTab}`}
        aria-labelledby={`settings-tab-${activeTab}`}
      >
        {activeTab === "general" && (
          <div className="space-y-6">
            <ReferenceDollarCard />
            <RatesOverviewCard />
          </div>
        )}
        {activeTab === "budgets" && (
          <div className="space-y-6">
            <BudgetsManagerCard />
            <AlertRulesCard />
          </div>
        )}
        {activeTab === "categories" && <CategoriesManagerCard />}
        {activeTab === "payment-methods" && <PaymentMethodsManagerCard />}
      </div>
    </section>
  );
}
