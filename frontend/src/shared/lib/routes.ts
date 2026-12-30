export type CardsAndFixedTab = "cards" | "fixed" | "installments";
export type AnalyticsTab = "summary" | "structure" | "pace" | "forecast";

export function getCardsTabPath(tab: CardsAndFixedTab = "cards"): string {
  return tab === "cards" ? "/cards" : `/cards?tab=${tab}`;
}

export function getAnalyticsTabPath(tab: AnalyticsTab = "summary"): string {
  return tab === "summary" ? "/analytics" : `/analytics?tab=${tab}`;
}
