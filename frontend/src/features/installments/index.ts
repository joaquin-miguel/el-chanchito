// Intentionally omits `InstallmentsPanel` (lazy-loaded via `app/pages/CardsAndFixedPage`) so
// eager routes like `DashboardPage` do not pull the management UI into the main chunk.
export type { Installment } from "@/features/installments/api";
export { useInstallmentsQuery } from "@/features/installments/queries";
