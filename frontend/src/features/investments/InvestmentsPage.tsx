import { useMemo, useState } from "react";
import { AlertCircle, Loader2, Pencil, Plus, Trash2 } from "lucide-react";

import {
  INVESTMENT_TYPE_LABELS,
  type Investment,
  type InvestmentType,
} from "@/features/investments/api";
import { InvestmentFormDialog } from "@/features/investments/InvestmentFormDialog";
import {
  useDeleteInvestmentMutation,
  useInvestmentsQuery,
} from "@/features/investments/queries";
import { getApiErrorMessage } from "@/shared/api/errors";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { MonthSelector } from "@/shared/components/MonthSelector";
import { Button } from "@/shared/components/ui/button";
import { Card, CardContent } from "@/shared/components/ui/card";
import { useArtToday } from "@/shared/hooks/useArtToday";
import {
  formatDisplayDate,
  formatMonthLabel,
  formatShortDisplayDate,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  formatCents,
  formatMoney,
  formatRate,
  parseAmountToCents,
} from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

type ActiveTab = "month" | "all";

const TYPE_BADGE_STYLES: Record<InvestmentType, string> = {
  compra_usd: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
  venta_usd: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  otro: "bg-secondary text-muted-foreground",
};

export function InvestmentsPage() {
  const { currentMonth: todayMonth, todayIsoDate } = useArtToday();
  const [selectedMonth, setSelectedMonth] = useState<YearMonth>(todayMonth);
  const [activeTab, setActiveTab] = useState<ActiveTab>("month");
  const [formOpen, setFormOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<Investment | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<Investment | null>(null);

  const listQuery = useInvestmentsQuery({
    year: selectedMonth.year,
    month: selectedMonth.month,
    includeAll: activeTab === "all",
  });
  const deleteMutation = useDeleteInvestmentMutation();

  const items = useMemo(() => listQuery.data ?? [], [listQuery.data]);

  const summary = useMemo(() => {
    let totalArsCents = 0n;
    let boughtUsdCents = 0n;
    let soldUsdCents = 0n;

    for (const item of items) {
      totalArsCents += parseAmountToCents(item.monto_ars);
      const usdCents = parseAmountToCents(item.monto_usd);
      if (item.tipo === "compra_usd") {
        boughtUsdCents += usdCents;
      } else if (item.tipo === "venta_usd") {
        soldUsdCents += usdCents;
      }
    }

    return {
      totalArsCents,
      boughtUsdCents,
      soldUsdCents,
      netUsdCents: boughtUsdCents - soldUsdCents,
    };
  }, [items]);

  function openCreateDialog(): void {
    setEditingItem(null);
    setFormOpen(true);
  }

  function openEditDialog(item: Investment): void {
    setEditingItem(item);
    setFormOpen(true);
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Inversiones</h1>
          <p className="text-sm text-muted-foreground">
            Registro de compra/venta de dólares y otras operaciones en ARS y USD.
          </p>
        </div>

        <Button type="button" onClick={openCreateDialog}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Nueva inversión
        </Button>
      </header>

      {/* Filter bar */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="inline-flex rounded-lg border border-border bg-card p-1">
          {(
            [
              { value: "month", label: "Del mes" },
              { value: "all", label: "Todas" },
            ] as const
          ).map((tab) => (
            <button
              key={tab.value}
              type="button"
              onClick={() => setActiveTab(tab.value)}
              className={cn(
                "rounded-md px-3 py-1.5 text-sm font-medium transition-colors",
                activeTab === tab.value
                  ? "bg-accent text-accent-foreground"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === "month" && (
          <MonthSelector
            selectedMonth={selectedMonth}
            todayMonth={todayMonth}
            onChange={setSelectedMonth}
            todayButtonPosition="left"
          />
        )}
      </div>

      {/* Compact summary KPIs */}
      <div className="grid gap-3 sm:grid-cols-3">
        <Card>
          <CardContent className="p-4">
            <p className="text-xs font-medium text-muted-foreground">Total operado en ARS</p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-foreground">
              {formatCents(summary.totalArsCents, "ARS")}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {items.length} {items.length === 1 ? "operación" : "operaciones"}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <p className="text-xs font-medium text-muted-foreground">USD neto (compra − venta)</p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-foreground">
              {formatCents(summary.netUsdCents, "USD")}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              Compras: {formatCents(summary.boughtUsdCents, "USD")}
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="p-4">
            <p className="text-xs font-medium text-muted-foreground">Ventas USD</p>
            <p className="mt-1 text-xl font-semibold tabular-nums text-foreground">
              {formatCents(summary.soldUsdCents, "USD")}
            </p>
            <p className="mt-0.5 text-xs text-muted-foreground">
              {activeTab === "month" ? formatMonthLabel(selectedMonth) : "Histórico completo"}
            </p>
          </CardContent>
        </Card>
      </div>

      {/* Content */}
      {listQuery.isError && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>
            {getApiErrorMessage(listQuery.error, "No se pudieron cargar las inversiones.")}
          </span>
        </div>
      )}

      {listQuery.isLoading ? (
        <Card>
          <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            Cargando inversiones…
          </CardContent>
        </Card>
      ) : items.length === 0 ? (
        <Card>
          <CardContent className="py-10 text-center">
            <p className="text-sm font-medium text-foreground">
              No hay inversiones registradas{" "}
              {activeTab === "month" ? `en ${formatMonthLabel(selectedMonth)}` : "todavía"}.
            </p>
            <p className="mt-1 text-xs text-muted-foreground">
              Cargá una compra o venta de USD para llevar el seguimiento de tus cotizaciones.
            </p>
          </CardContent>
        </Card>
      ) : (
        <>
          {/* Desktop table */}
          <Card className="hidden overflow-hidden md:block">
            <table className="w-full text-sm">
              <thead className="border-b border-border bg-secondary/40 text-left text-xs text-muted-foreground">
                <tr>
                  <th className="px-4 py-3 font-medium">Fecha</th>
                  <th className="px-4 py-3 font-medium">Tipo</th>
                  <th className="px-4 py-3 text-right font-medium">Monto ARS</th>
                  <th className="px-4 py-3 text-right font-medium">Monto USD</th>
                  <th className="px-4 py-3 text-right font-medium">Cotización</th>
                  <th className="px-4 py-3 text-right font-medium">Acciones</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {items.map((item) => (
                  <tr key={item.id_inversion} className="hover:bg-secondary/30">
                    <td className="px-4 py-3 tabular-nums text-foreground">
                      {formatDisplayDate(item.fecha)}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={cn(
                          "inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium",
                          TYPE_BADGE_STYLES[item.tipo],
                        )}
                      >
                        {INVESTMENT_TYPE_LABELS[item.tipo]}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right font-medium tabular-nums text-foreground">
                      {formatMoney(item.monto_ars, "ARS")}
                    </td>
                    <td className="px-4 py-3 text-right font-medium tabular-nums text-foreground">
                      {formatMoney(item.monto_usd, "USD")}
                    </td>
                    <td className="px-4 py-3 text-right tabular-nums text-muted-foreground">
                      {formatRate(item.cotizacion)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex items-center gap-1">
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8"
                          aria-label={`Editar inversión del ${formatDisplayDate(item.fecha)}`}
                          onClick={() => openEditDialog(item)}
                        >
                          <Pencil className="h-4 w-4" aria-hidden="true" />
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          size="icon"
                          className="h-8 w-8 text-destructive hover:text-destructive"
                          aria-label={`Eliminar inversión del ${formatDisplayDate(item.fecha)}`}
                          onClick={() => setDeleteTarget(item)}
                        >
                          <Trash2 className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>

          {/* Mobile cards */}
          <div className="space-y-3 md:hidden">
            {items.map((item) => (
              <Card key={item.id_inversion}>
                <CardContent className="space-y-2.5 p-4">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span
                        className={cn(
                          "inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium",
                          TYPE_BADGE_STYLES[item.tipo],
                        )}
                      >
                        {INVESTMENT_TYPE_LABELS[item.tipo]}
                      </span>
                      <span className="text-xs text-muted-foreground">
                        {formatShortDisplayDate(item.fecha)}
                      </span>
                    </div>
                    <div className="flex items-center gap-1">
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8"
                        aria-label="Editar inversión"
                        onClick={() => openEditDialog(item)}
                      >
                        <Pencil className="h-4 w-4" aria-hidden="true" />
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        className="h-8 w-8 text-destructive hover:text-destructive"
                        aria-label="Eliminar inversión"
                        onClick={() => setDeleteTarget(item)}
                      >
                        <Trash2 className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>

                  <div className="flex items-baseline justify-between gap-2">
                    <span className="text-base font-semibold tabular-nums text-foreground">
                      {formatMoney(item.monto_usd, "USD")}
                    </span>
                    <span className="text-sm font-medium tabular-nums text-foreground">
                      {formatMoney(item.monto_ars, "ARS")}
                    </span>
                  </div>

                  <p className="text-xs tabular-nums text-muted-foreground">
                    Cotización aplicada: {formatRate(item.cotizacion)}
                  </p>
                </CardContent>
              </Card>
            ))}
          </div>
        </>
      )}

      <InvestmentFormDialog
        open={formOpen}
        onOpenChange={setFormOpen}
        investment={editingItem}
        defaultDate={todayIsoDate}
      />

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) {
            setDeleteTarget(null);
          }
        }}
        title="Eliminar inversión"
        description={
          deleteTarget
            ? `¿Eliminar ${INVESTMENT_TYPE_LABELS[deleteTarget.tipo]} del ${formatDisplayDate(deleteTarget.fecha)} (${formatMoney(deleteTarget.monto_usd, "USD")})? Esta acción no se puede deshacer.`
            : ""
        }
        onConfirm={async () => {
          if (deleteTarget) {
            await deleteMutation.mutateAsync(deleteTarget.id_inversion);
          }
        }}
      />
    </div>
  );
}
