export type CardsAndFixedTab = "cards" | "fixed" | "installments";

export function getCardsTabPath(tab: CardsAndFixedTab = "cards"): string {
  return tab === "cards" ? "/cards" : `/cards?tab=${tab}`;
}
