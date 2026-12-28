// Intentionally omits chart panels (composed lazily in `app/pages/AnalyticsPage`) so other
// features can import query keys, hooks, and types without pulling Recharts into the main chunk.
export type {
  CategoryBreakdown,
  CategoryExpenseItem,
  MonthlyEvolution,
  MonthlyEvolutionPoint,
  MonthlySummary,
} from "@/features/analytics/api";
export { REFERENCE_DOLLAR_LABELS, toConsolidatedArsCents } from "@/features/analytics/chart-format";
export {
  analyticsKeys,
  useAnalyticsCategoriesQuery,
  useAnalyticsEvolutionQuery,
  useAnalyticsSummaryQuery,
} from "@/features/analytics/queries";
