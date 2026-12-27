import { useState } from "react";
import { AlertCircle } from "lucide-react";

import { useCategoriesQuery } from "@/features/categories";
import {
  InstallmentFormFields,
  useCreateInstallmentMutation,
  type InstallmentCreate,
} from "@/features/installments";
import {
  useCreateExpenseMutation,
  useCreateIncomeMutation,
} from "@/features/movements/queries";
import { QuickExpenseForm } from "@/features/movements/QuickExpenseForm";
import { QuickIncomeForm } from "@/features/movements/QuickIncomeForm";
import { usePaymentMethodsQuery } from "@/features/payment-methods";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";
import { getCurrentArtMonth, parseIsoYearMonth } from "@/shared/lib/dates";

type QuickEntryMode = "expense" | "installment" | "income";

const MODE_OPTIONS = [
  { value: "expense" as const, label: "Gasto" },
  { value: "installment" as const, label: "Cuotas" },
  { value: "income" as const, label: "Ingreso" },
] as const;

const MODE_DESCRIPTIONS: Record<QuickEntryMode, string> = {
  expense: "Monto y categoría alcanzan para registrar un gasto variable en segundos.",
  installment: "Cargá una compra en cuotas; el cronograma al centavo se calcula al vuelo.",
  income: "Registrá un ingreso en ARS o USD en pocos pasos.",
};

interface QuickMovementDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  defaultDate: string;
}

function QuickInstallmentForm({
  defaultDate,
  isSubmitting,
  onSubmitInstallment,
  onClose,
}: {
  defaultDate: string;
  isSubmitting: boolean;
  onSubmitInstallment: (payload: InstallmentCreate) => Promise<unknown>;
  onClose: () => void;
}) {
  const categoriesQuery = useCategoriesQuery();
  const paymentMethodsQuery = usePaymentMethodsQuery();
  const defaultFirstMonth = parseIsoYearMonth(defaultDate) ?? getCurrentArtMonth();

  return (
    <div className="space-y-3">
      {categoriesQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudieron cargar las categorías.</span>
        </div>
      )}

      {paymentMethodsQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>No se pudieron cargar los medios de pago. Podés guardar sin asignar.</span>
        </div>
      )}

      <InstallmentFormFields
        installment={null}
        defaultFirstMonth={defaultFirstMonth}
        categories={categoriesQuery.data ?? []}
        isLoadingCategories={categoriesQuery.isLoading}
        paymentMethods={paymentMethodsQuery.data ?? []}
        isLoadingPaymentMethods={paymentMethodsQuery.isLoading}
        isSubmitting={isSubmitting}
        onSubmitPayload={onSubmitInstallment}
        onClose={onClose}
        collapseFinancingByDefault
        autoFocusConcept
        referenceDate={defaultDate}
      />
    </div>
  );
}

function QuickMovementDialogBody({
  defaultDate,
  onClose,
}: {
  defaultDate: string;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<QuickEntryMode>("expense");
  const createExpenseMutation = useCreateExpenseMutation();
  const createInstallmentMutation = useCreateInstallmentMutation();
  const createIncomeMutation = useCreateIncomeMutation();
  const isSubmitting =
    createExpenseMutation.isPending ||
    createInstallmentMutation.isPending ||
    createIncomeMutation.isPending;

  return (
    <div className="space-y-4">
      <DialogHeader>
        <DialogTitle>Carga rápida</DialogTitle>
        <DialogDescription>{MODE_DESCRIPTIONS[mode]}</DialogDescription>
      </DialogHeader>

      <SegmentedToggle
        value={mode}
        options={MODE_OPTIONS}
        ariaLabel="Tipo de carga rápida"
        size="default"
        fullWidth
        disabled={isSubmitting}
        onChange={setMode}
      />

      {mode === "expense" && (
        <QuickExpenseForm
          defaultDate={defaultDate}
          isSubmitting={isSubmitting}
          onSubmitExpense={(payload) => createExpenseMutation.mutateAsync(payload)}
          onClose={onClose}
        />
      )}

      {mode === "installment" && (
        <QuickInstallmentForm
          defaultDate={defaultDate}
          isSubmitting={isSubmitting}
          onSubmitInstallment={(payload) => createInstallmentMutation.mutateAsync(payload)}
          onClose={onClose}
        />
      )}

      {mode === "income" && (
        <QuickIncomeForm
          defaultDate={defaultDate}
          isSubmitting={isSubmitting}
          onSubmitIncome={(payload) => createIncomeMutation.mutateAsync(payload)}
          onClose={onClose}
        />
      )}
    </div>
  );
}

export function QuickMovementDialog({
  open,
  onOpenChange,
  defaultDate,
}: QuickMovementDialogProps) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-lg">
        {open && (
          <QuickMovementDialogBody
            defaultDate={defaultDate}
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
