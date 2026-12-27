import type { Category } from "@/features/categories";
import type { Installment } from "@/features/installments/api";
import { InstallmentFormFields } from "@/features/installments/InstallmentFormFields";
import {
  useCreateInstallmentMutation,
  useUpdateInstallmentMutation,
} from "@/features/installments/queries";
import type { PaymentMethod } from "@/features/payment-methods";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";
import type { YearMonth } from "@/shared/lib/dates";

interface InstallmentFormDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  installment: Installment | null;
  defaultFirstMonth: YearMonth;
  categories: readonly Category[];
  isLoadingCategories?: boolean;
  paymentMethods: readonly PaymentMethod[];
  isLoadingPaymentMethods?: boolean;
}

export function InstallmentFormDialog({
  open,
  onOpenChange,
  installment,
  defaultFirstMonth,
  categories,
  isLoadingCategories = false,
  paymentMethods,
  isLoadingPaymentMethods = false,
}: InstallmentFormDialogProps) {
  const createMutation = useCreateInstallmentMutation();
  const updateMutation = useUpdateInstallmentMutation();
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const formKey = installment
    ? `edit-installment-${installment.id_cuota}`
    : `new-installment-${defaultFirstMonth.year}-${defaultFirstMonth.month}`;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto">
        <DialogHeader>
          <DialogTitle>
            {installment ? "Editar compra en cuotas" : "Nueva compra en cuotas"}
          </DialogTitle>
          <DialogDescription>
            El cronograma al centavo se calcula al vuelo según tus términos.
          </DialogDescription>
        </DialogHeader>

        {open && (
          <InstallmentFormFields
            key={formKey}
            installment={installment}
            defaultFirstMonth={defaultFirstMonth}
            categories={categories}
            isLoadingCategories={isLoadingCategories}
            paymentMethods={paymentMethods}
            isLoadingPaymentMethods={isLoadingPaymentMethods}
            isSubmitting={isSubmitting}
            onSubmitPayload={(payload) =>
              installment
                ? updateMutation.mutateAsync({ id: installment.id_cuota, payload })
                : createMutation.mutateAsync(payload)
            }
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
