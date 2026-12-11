import { useState } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Trash2 } from "lucide-react";

import {
  INVESTMENT_TYPE_LABELS,
  useDeleteInvestmentMutation,
  useInvestmentsQuery,
  type Investment,
  type InvestmentType,
} from "@/features/investments/api";
import { InvestmentFormDialog } from "@/features/investments/InvestmentFormDialog";
import { getApiErrorMessage } from "@/shared/api/errors";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatDisplayDate, formatMonthLabel, type YearMonth } from "@/shared/lib/dates";
import { formatMoney, formatRate } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const TYPE_BADGES: Record<InvestmentType, string> = {
  compra_usd: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
  venta_usd: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  otro: "bg-secondary text-muted-foreground",
};

export function InvestmentsPage() {
  const { currentMonth: todayMonth, todayIsoDate } = useArtToday();
  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(todayMonth);
  const [includeAll, setIncludeAll] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Investment | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Investment | null>(null);

  const listQuery = useInvestmentsQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    includeAll,
  });
  const deleteMutation = useDeleteInvestmentMutation();
  const items = listQuery.data ?? [];

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Inversiones</h1>
          <p className="text-sm text-muted-foreground">Compra/venta de USD y otras operaciones.</p>
        </div>
        <Button
          type="button"
          onClick={() => {
            setEditingItem(null);
            setFormOpen(true);
          }}
        >
          <Plus className="h-4 w-4" /> Nueva inversión
        </Button>
      </header>

      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="inline-flex rounded-lg border border-border bg-card p-1">
          {[
            { all: false, label: "Del mes" },
            { all: true, label: "Todas" },
          ].map((tab) => (
            <button
              key={tab.label}
              type="button"
              onClick={() => setIncludeAll(tab.all)}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                includeAll === tab.all
                  ? "bg-accent text-accent-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {!includeAll && (
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={todayMonth}
            onChange={setSelectedMonth}
            todayButtonPosition="left"
          />
        )}
      </div>

      {listQuery.isError && (
        <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
          <AlertCircle className="h-4 w-4 shrink-0" />
          {getApiErrorMessage(listQuery.error, "No se pudieron cargar las inversiones.")}
        </p>
      )}

      {listQuery.isLoading ? (
        <Card>
          <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Cargando inversiones…
          </CardContent>
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center text-sm text-muted-foreground">
            No hay inversiones registradas {includeAll ? "todavía" : `en ${formatMonthLabel(selectedMonth)}`}.
          </CardContent>
        </Card>
      ) : (
        <Card className="divide-y divide-border overflow-hidden">
          {items.map((item) => (
            <div
              key={item.id_inversion}
              className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-center gap-3">
                <span className={cn("rounded-full px-2.5 py-0.5 text-xs font-medium", TYPE_BADGES[item.tipo])}>
                  {INVESTMENT_TYPE_LABELS[item.tipo]}
                </span>
                <span className="text-sm tabular-nums text-muted-foreground">
                  {formatDisplayDate(item.fecha)}
                </span>
              </div>

              <div className="flex items-center justify-between gap-4 sm:justify-end">
                <div className="text-left sm:text-right tabular-nums">
                  <p className="text-sm font-semibold text-foreground">
                    {formatMoney(item.monto_usd, "USD")}{" "}
                    <span className="font-normal text-muted-foreground">
                      · {formatMoney(item.monto_ars, "ARS")}
                    </span>
                  </p>
                  <p className="text-xs text-muted-foreground">Cotiz. {formatRate(item.cotizacion)}</p>
                </div>

                <div className="flex items-center gap-1">
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="h-8 w-8"
                    aria-label="Editar inversión"
                    onClick={() => {
                      setEditingItem(item);
                      setFormOpen(true);
                    }}
                  >
                    <Pencil className="h-4 w-4" />
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    className="h-8 w-8 text-destructive hover:text-destructive"
                    aria-label="Eliminar inversión"
                    onClick={() => setDeleteTarget(item)}
                  >
                    <Trash2 className="h-4 w-4" />
                  </Button>
                </div>
              </div>
            </div>
          ))}
        </Card>
      )}

      <InvestmentFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        investment={editingItem}
        defaultDate={todayIsoDate}
      />

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title="Eliminar inversión"
        description={
          deleteTarget
            ? `¿Eliminar ${INVESTMENT_TYPE_LABELS[deleteTarget.tipo]} del ${formatDisplayDate(deleteTarget.fecha)} (${formatMoney(deleteTarget.monto_usd, "USD")})?`
            : ""
        }
        onConfirm={async () => {
          if (deleteTarget) await deleteMutation.mutateAsync(deleteTarget.id_inversion);
        }}
      />
    </div>
  );
}
