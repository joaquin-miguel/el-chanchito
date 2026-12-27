// Intentionally omits `InstallmentsPanel` and `InstallmentFormDialog` (lazy-loaded via
// `app/pages/CardsAndFixedPage`) so eager routes do not pull the management UI into the main chunk.
export type { Installment, InstallmentCreate } from "@/features/installments/api";
export {
  InstallmentFormFields,
  type InstallmentFormFieldsProps,
} from "@/features/installments/InstallmentFormFields";
export {
  useCreateInstallmentMutation,
  useInstallmentsQuery,
} from "@/features/installments/queries";
