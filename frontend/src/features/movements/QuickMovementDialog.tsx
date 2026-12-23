import { useState } from "react";

import {
  useCreateExpenseMutation,
  useCreateIncomeMutation,
} from "@/features/movements/queries";
import { QuickExpenseForm } from "@/features/movements/QuickExpenseForm";
import { QuickIncomeForm } from "@/features/movements/QuickIncomeForm";
import { SegmentedToggle } from "@/shared/components/SegmentedToggle";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";

type QuickEntryMode = "expense" | "income";

const MODE_OPTIONS = [
  { value: "expense" as const, label: "Gasto" },
  { value: "income" as const, label: "Ingreso" },
] as const;

interface QuickMovementDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  defaultDate: string;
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
  const createIncomeMutation = useCreateIncomeMutation();
  const isSubmitting = createExpenseMutation.isPending || createIncomeMutation.isPending;

  return (
    <div className="space-y-4">
      <DialogHeader>
        <DialogTitle>Carga rápida</DialogTitle>
        <DialogDescription>
          {mode === "expense"
            ? "Monto y categoría alcanzan para registrar un gasto variable en segundos."
            : "Registrá un ingreso en ARS o USD en pocos pasos."}
        </DialogDescription>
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

      {mode === "expense" ? (
        <QuickExpenseForm
          defaultDate={defaultDate}
          isSubmitting={isSubmitting}
          onSubmitExpense={(payload) => createExpenseMutation.mutateAsync(payload)}
          onClose={onClose}
        />
      ) : (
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
