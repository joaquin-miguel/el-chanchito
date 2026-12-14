// Intentionally omits `AnalyticsPage` (lazy-loaded in `app/router.tsx`) so other features can
// import query keys, hooks, and types from this barrel without pulling Recharts into the main chunk.
export type {
  CategoryBreakdown,
  CategoryExpenseItem,
  CommittedInstallmentMonth,
  CommittedInstallments,
  MonthlyEvolution,
  MonthlyEvolutionPoint,
  MonthlySummary,
} from "@/features/analytics/api";
export { REFERENCE_DOLLAR_LABELS } from "@/features/analytics/chart-format";
export {
  analyticsKeys,
  useAnalyticsCategoriesQuery,
  useAnalyticsCommittedInstallmentsQuery,
  useAnalyticsEvolutionQuery,
  useAnalyticsSummaryQuery,
} from "@/features/analytics/queries";
