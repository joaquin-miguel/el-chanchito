import { AlertCircle, Loader2 } from "lucide-react";

import { FINANCING_MODE_LABELS, type Installment } from "@/features/installments/api";
import { useInstallmentDetailQuery } from "@/features/installments/queries";
import { Button } from "@/shared/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";
import { formatIsoMonthLabel, type YearMonth } from "@/shared/lib/dates";
import { formatMoney } from "@/shared/lib/money";

interface InstallmentScheduleDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  installment: Installment | null;
  referenceMonth: YearMonth;
  categoryName: string;
}

export function InstallmentScheduleDialog({
  open,
  onOpenChange,
  installment,
  referenceMonth,
  categoryName,
}: InstallmentScheduleDialogProps) {
  const detailQuery = useInstallmentDetailQuery(
    installment
      ? { id: installment.id_cuota, year: referenceMonth.year, month: referenceMonth.month }
      : null,
    { enabled: open && installment !== null },
  );

  const detail = detailQuery.data;

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-xl">
        <DialogHeader>
          <DialogTitle>{installment?.concepto ?? "Cronograma"}</DialogTitle>
          <DialogDescription>
            {categoryName}
            {installment
              ? ` · ${installment.cant_cuotas} cuotas (${FINANCING_MODE_LABELS[installment.financing_mode]})`
              : ""}
          </DialogDescription>
        </DialogHeader>

        {detailQuery.isLoading ? (
          <div className="flex items-center justify-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>Calculando cronograma…</span>
          </div>
        ) : detailQuery.isError || !detail ? (
          <div
            role="alert"
            className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
          >
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>No se pudo cargar el cronograma completo.</span>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2 rounded-lg border border-border bg-secondary/40 p-3 text-xs tabular-nums">
              <div>
                <p className="text-muted-foreground">Contado</p>
                <p className="font-semibold text-foreground">
                  {formatMoney(detail.monto_total, detail.moneda)}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">Financiado</p>
                <p className="font-semibold text-foreground">
                  {formatMoney(detail.total_financiado, detail.moneda)}
                </p>
              </div>
              <div>
                <p className="text-muted-foreground">Restante</p>
                <p className="font-semibold text-primary">
                  {formatMoney(detail.monto_restante, detail.moneda)}
                </p>
              </div>
            </div>

            <div className="max-h-72 overflow-y-auto rounded-lg border border-border">
              <table className="w-full text-left text-sm">
                <thead className="sticky top-0 border-b border-border bg-secondary text-xs font-medium text-muted-foreground">
                  <tr>
                    <th className="px-3 py-2">#</th>
                    <th className="px-3 py-2">Mes</th>
                    <th className="px-3 py-2 text-right">Monto</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border tabular-nums">
                  {detail.cronograma.map((entry) => (
                    <tr
                      key={entry.numero_cuota}
                      className={
                        entry.mes === detail.reference_month ? "bg-accent/50 font-medium" : undefined
                      }
                    >
                      <td className="px-3 py-2 text-muted-foreground">{entry.numero_cuota}</td>
                      <td className="px-3 py-2 text-foreground">
                        {formatIsoMonthLabel(entry.mes)}
                      </td>
                      <td className="px-3 py-2 text-right font-semibold text-foreground">
                        {formatMoney(entry.monto, detail.moneda)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        <DialogFooter>
          <Button type="button" variant="outline" onClick={() => onOpenChange(false)}>
            Cerrar
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
