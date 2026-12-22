// Intentionally omits `SettingsPage` and its panel cards (lazy-loaded via `app/router.tsx`)
// so other features can import settings hooks, types, and route helpers without pulling settings
// UI into the main chunk.
export {
  DEFAULT_BUDGET_RULES,
  useSettingsQuery,
  type BudgetRules,
  type ReferenceDollar,
  type UserSettings,
} from "@/features/settings/api";
export { getSettingsTabPath, type SettingsTab } from "@/features/settings/routes";
