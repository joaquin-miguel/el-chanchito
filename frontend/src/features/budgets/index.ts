// Intentionally omits `BudgetsManagerCard` (used only inside lazy `SettingsPage`) so
// eager routes like `DashboardPage` do not pull the management UI into the initial chunk.
// Cross-feature query invalidations import `budgetKeys` directly from `@/features/budgets/queries`
// to keep non-budget routes free of `BudgetProgressCard` bytes and avoid circular barrel imports.
export {
  type BudgetAlertStatus,
  type BudgetConfig,
  type BudgetConfigList,
  type BudgetStatusParams,
  type BudgetUpsert,
  type CategoryBudgetConfig,
  type CategoryBudgetStatus,
  type GlobalBudgetStatus,
  type MonthlyBudgetStatus,
} from "@/features/budgets/api";
export { BudgetProgressCard } from "@/features/budgets/BudgetProgressCard";
export {
  budgetKeys,
  useBudgetsQuery,
  useBudgetStatusQuery,
  useDeleteCategoryBudgetMutation,
  useDeleteGlobalBudgetMutation,
  useUpsertCategoryBudgetMutation,
  useUpsertGlobalBudgetMutation,
} from "@/features/budgets/queries";
