// Intentionally omits `SettingsPage` (lazy-loaded in `app/router.tsx`) so other features can
// import settings hooks and types without pulling the settings UI into the main chunk.
export {
  DEFAULT_BUDGET_RULES,
  useSettingsQuery,
  type BudgetRules,
  type ReferenceDollar,
  type UserSettings,
} from "@/features/settings/api";
