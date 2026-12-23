export type SettingsTab = "general" | "budgets" | "categories";

export function getSettingsTabPath(tab: SettingsTab = "general"): string {
  return tab === "general" ? "/settings" : `/settings?tab=${tab}`;
}
