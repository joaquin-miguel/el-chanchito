import { useState } from "react";
import { AlertCircle, AlertTriangle, Loader2, Target } from "lucide-react";

import { CategoryBudgetsSection } from "@/features/budgets/CategoryBudgetsSection";
import { getCategorySumExceedsGlobal } from "@/features/budgets/format";
import { GlobalBudgetFormSection } from "@/features/budgets/GlobalBudgetFormSection";
import {
  useBudgetsQuery,
  useBudgetStatusQuery,
  useDeleteCategoryBudgetMutation,
  useDeleteGlobalBudgetMutation,
  useUpsertCategoryBudgetMutation,
  useUpsertGlobalBudgetMutation,
} from "@/features/budgets/queries";
import { useCategoriesQuery } from "@/features/categories";
import { getApiErrorMessage } from "@/shared/api/errors";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatMoney } from "@/shared/lib/money";

type DeleteTarget =
  | { kind: "global" }
  | { kind: "category"; categoriaId: number; nombre: string };

export function BudgetsManagerCard() {
  const { currentMonth } = useArtToday();
  const budgetsQuery = useBudgetsQuery();
  const categoriesQuery = useCategoriesQuery();

  const globalBudget = budgetsQuery.data?.global_budget ?? null;
  const categoryBudgets = budgetsQuery.data?.category_budgets ?? [];

  // Share the exact current-month cache key with Dashboard/Analytics and skip querying status
  // unless both global and category caps exist (only used here for the coherence hint).
  const statusQuery = useBudgetStatusQuery(currentMonth, {
    enabled: globalBudget !== null && categoryBudgets.length > 0,
  });

  const upsertGlobal = useUpsertGlobalBudgetMutation();
  const deleteGlobal = useDeleteGlobalBudgetMutation();
  const upsertCategory = useUpsertCategoryBudgetMutation();
  const deleteCategory = useDeleteCategoryBudgetMutation();

  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);

  const coherenceWarning = getCategorySumExceedsGlobal(statusQuery.data);

  async function handleConfirmDelete(): Promise<void> {
    if (!deleteTarget) return;
    if (deleteTarget.kind === "global") {
      await deleteGlobal.mutateAsync();
    } else {
      await deleteCategory.mutateAsync(deleteTarget.categoriaId);
    }
  }

  return (
    <Card id="presupuestos" className="scroll-mt-6">
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
        <div>
          <CardTitle className="flex items-center gap-2 text-base">
            <Target className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
            Tope de gasto mensual y presupuestos
          </CardTitle>
          <CardDescription>
            Definí un tope global de egresos para obligarte a ahorrar y topes opcionales por
            categoría (en ARS o USD).
          </CardDescription>
        </div>
        {(globalBudget || categoryBudgets.length > 0) && (
          <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-medium tabular-nums text-muted-foreground">
            {globalBudget ? "Tope global activo" : "Sin tope global"}
            {categoryBudgets.length > 0 ? ` · ${categoryBudgets.length} cat.` : ""}
          </span>
        )}
      </CardHeader>

      <CardContent className="space-y-6">
        {budgetsQuery.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Cargando presupuestos…
          </p>
        ) : budgetsQuery.isError ? (
          <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {getApiErrorMessage(budgetsQuery.error, "No se pudieron cargar los presupuestos.")}
          </p>
        ) : (
          <>
            <GlobalBudgetFormSection
              key={globalBudget?.id_presupuesto ?? "none"}
              globalBudget={globalBudget}
              isSaving={upsertGlobal.isPending}
              isDeleting={deleteGlobal.isPending}
              onSave={async (payload) => {
                await upsertGlobal.mutateAsync(payload);
              }}
              onRequestDelete={() => setDeleteTarget({ kind: "global" })}
            />

            {coherenceWarning && (
              <div
                role="status"
                className="flex items-start gap-2 rounded-lg border border-warning/40 bg-warning/10 px-3 py-2.5 text-xs text-warning"
              >
                <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                <span>
                  La suma de tus presupuestos por categoría (
                  <strong className="tabular-nums">
                    {formatMoney(coherenceWarning.categorySumArs, "ARS")}
                  </strong>
                  ) supera tu tope global mensual (
                  <strong className="tabular-nums">
                    {formatMoney(coherenceWarning.globalCapArs, "ARS")}
                  </strong>
                  ). No bloquea el uso, pero conviene revisarlos para mantener tu meta de ahorro.
                </span>
              </div>
            )}

            <CategoryBudgetsSection
              categoryBudgets={categoryBudgets}
              allCategories={categoriesQuery.data ?? []}
              categoriesLoading={categoriesQuery.isLoading}
              categoriesError={categoriesQuery.error}
              isSaving={upsertCategory.isPending}
              isDeleting={deleteCategory.isPending}
              onUpsert={async (categoriaId, payload) => {
                await upsertCategory.mutateAsync({ categoriaId, payload });
              }}
              onRequestDelete={(categoriaId, nombre) =>
                setDeleteTarget({ kind: "category", categoriaId, nombre })
              }
            />
          </>
        )}
      </CardContent>

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => {
          if (!open) setDeleteTarget(null);
        }}
        title={
          deleteTarget?.kind === "global"
            ? "Quitar tope global mensual"
            : `Quitar presupuesto de ${deleteTarget?.nombre ?? "categoría"}`
        }
        description={
          deleteTarget?.kind === "global"
            ? "Se eliminará el tope global mensual y dejará de mostrarse la barra y línea de referencia hasta que definas uno nuevo."
            : "Se eliminará el tope configurado para esta categoría sin afectar tus gastos registrados."
        }
        onConfirm={handleConfirmDelete}
      />
    </Card>
  );
}
