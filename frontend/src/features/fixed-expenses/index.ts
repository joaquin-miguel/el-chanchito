export type {
  FixedExpense,
  FixedExpenseCreate,
  FixedExpenseCurrency,
  FixedExpensesHistoryParams,
  FixedExpenseUpdate,
  FixedExpenseVersionCreate,
  FixedExpenseVersionResult,
  MonthlyFixedExpensesParams,
} from "@/features/fixed-expenses/api";
export { FixedExpensesPage } from "@/features/fixed-expenses/FixedExpensesPage";
export {
  fixedExpenseKeys,
  useCreateFixedExpenseMutation,
  useCreateFixedExpenseVersionMutation,
  useDeleteFixedExpenseMutation,
  useFixedExpensesHistoryQuery,
  useMonthlyFixedExpensesQuery,
  useUpdateFixedExpenseMutation,
} from "@/features/fixed-expenses/queries";
