import { SlidersHorizontal, Tags, Target } from "lucide-react";

import { BudgetsManagerCard } from "@/features/budgets/BudgetsManagerCard";
import { CategoriesManagerCard } from "@/features/categories/CategoriesManagerCard";
import { RatesOverviewCard } from "@/features/rates/RatesOverviewCard";
import { AlertRulesCard } from "@/features/settings/AlertRulesCard";
import { ReferenceDollarCard } from "@/features/settings/ReferenceDollarCard";
import type { SettingsTab } from "@/features/settings/routes";
import { PageTabPanel, PageTabs, type PageTabItem } from "@/shared/components/PageTabs";
import { useUrlTab } from "@/shared/hooks/useUrlTab";

const SETTINGS_TABS: readonly PageTabItem<SettingsTab>[] = [
  { value: "general", label: "General", icon: SlidersHorizontal },
  { value: "budgets", label: "Presupuestos", icon: Target },
  { value: "categories", label: "Categorías", icon: Tags },
];

const LEGACY_BUDGETS_HASH = "#presupuestos";

function parseSettingsTab(tabParam: string | null, hash: string): SettingsTab {
  switch (tabParam) {
    case "general":
    case "budgets":
    case "categories":
      return tabParam;
    default:
      // Preserve legacy `/settings#presupuestos` deep-links after migrating to `?tab=budgets`.
      return hash === LEGACY_BUDGETS_HASH ? "budgets" : "general";
  }
}

export function SettingsPage() {
  const { activeTab, setActiveTab } = useUrlTab({
    defaultTab: "general",
    parseTab: parseSettingsTab,
    legacyHashToClear: LEGACY_BUDGETS_HASH,
  });

  return (
    <section className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Configuración</h1>
        <p className="text-sm text-muted-foreground">
          Preferencias generales, presupuestos y categorías.
        </p>
      </header>

      <PageTabs
        tabs={SETTINGS_TABS}
        value={activeTab}
        onChange={setActiveTab}
        ariaLabel="Secciones de configuración"
        idPrefix="settings"
      />

      <PageTabPanel idPrefix="settings" value={activeTab}>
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
      </PageTabPanel>
    </section>
  );
}
