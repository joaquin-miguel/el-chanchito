export type SettingsTab = "general" | "budgets" | "categories" | "payment-methods";

export function getSettingsTabPath(tab: SettingsTab = "general"): string {
  return tab === "general" ? "/settings" : `/settings?tab=${tab}`;
}
