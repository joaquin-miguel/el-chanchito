import { useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, Check, Loader2, Pencil, Plus, Trash2, X } from "lucide-react";

import type { BudgetUpsert, CategoryBudgetConfig } from "@/features/budgets/api";
import type { Category } from "@/features/categories";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";
import {
  formatMoney,
  formatMoneyForInput,
  parseMoneyInput,
  type CurrencyCode,
} from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

interface CategoryEditDraft {
  categoriaId: number;
  monto: string;
  moneda: CurrencyCode;
}

interface CategoryBudgetsSectionProps {
  categoryBudgets: readonly CategoryBudgetConfig[];
  allCategories: readonly Category[];
  categoriesLoading: boolean;
  categoriesError: unknown;
  isSaving: boolean;
  isDeleting: boolean;
  onUpsert: (categoriaId: number, payload: BudgetUpsert) => Promise<void>;
  onRequestDelete: (categoriaId: number, nombre: string) => void;
}

export function CategoryBudgetsSection({
  categoryBudgets,
  allCategories,
  categoriesLoading,
  categoriesError,
  isSaving,
  isDeleting,
  onUpsert,
  onRequestDelete,
}: CategoryBudgetsSectionProps) {
  const [newCategoryId, setNewCategoryId] = useState("");
  const [newAmount, setNewAmount] = useState("");
  const [newCurrency, setNewCurrency] = useState<CurrencyCode>("ARS");
  const [editing, setEditing] = useState<CategoryEditDraft | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const isBusy = isSaving || isDeleting;
  const budgetedIds = new Set(categoryBudgets.map((item) => item.categoria_id));
  const availableCategories = allCategories.filter(
    (category) => category.activa && !budgetedIds.has(category.id_categoria),
  );
  const selectedNewCategoryId =
    newCategoryId && availableCategories.some((c) => String(c.id_categoria) === newCategoryId)
      ? newCategoryId
      : availableCategories[0]
        ? String(availableCategories[0].id_categoria)
        : "";

  async function handleCreate(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const categoriaId = Number.parseInt(selectedNewCategoryId, 10);
    if (!Number.isFinite(categoriaId) || categoriaId < 1) {
      setErrorMessage("Elegí una categoría activa.");
      return;
    }

    const parsed = parseMoneyInput(newAmount);
    if (!parsed.ok) {
      setErrorMessage(parsed.error);
      return;
    }

    try {
      await onUpsert(categoriaId, { monto: parsed.value, moneda: newCurrency });
      setNewAmount("");
      setNewCategoryId("");
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "No se pudo guardar el presupuesto de la categoría."),
      );
    }
  }

  function startEdit(item: CategoryBudgetConfig): void {
    setErrorMessage(null);
    setEditing({
      categoriaId: item.categoria_id,
      monto: formatMoneyForInput(item.monto),
      moneda: item.moneda,
    });
  }

  async function handleSaveEdit(): Promise<void> {
    if (!editing) return;
    setErrorMessage(null);

    const parsed = parseMoneyInput(editing.monto);
    if (!parsed.ok) {
      setErrorMessage(parsed.error);
      return;
    }

    try {
      await onUpsert(editing.categoriaId, { monto: parsed.value, moneda: editing.moneda });
      setEditing(null);
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(error, "No se pudo actualizar el presupuesto de la categoría."),
      );
    }
  }

  function handleEditKeyDown(event: KeyboardEvent<HTMLInputElement>): void {
    if (event.key === "Escape") {
      event.preventDefault();
      setEditing(null);
    } else if (event.key === "Enter") {
      event.preventDefault();
      void handleSaveEdit();
    }
  }

  return (
    <div className="space-y-3">
      <div>
        <h3 className="text-sm font-semibold text-foreground">Presupuestos por categoría</h3>
        <p className="text-xs text-muted-foreground">
          Controlá rubros puntuales (ej. Comida, Salidas o Suscripciones en USD). Al filtrar esa
          categoría en Análisis verás su línea de tope.
        </p>
      </div>

      {categoriesLoading ? (
        <p className="flex items-center gap-2 text-xs text-muted-foreground">
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> Cargando categorías
          disponibles…
        </p>
      ) : categoriesError ? (
        <p role="alert" className="flex items-center gap-2 text-xs text-destructive">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {getApiErrorMessage(categoriesError, "No se pudieron cargar las categorías activas.")}
        </p>
      ) : availableCategories.length > 0 ? (
        <form
          onSubmit={(event) => void handleCreate(event)}
          className="grid gap-2 sm:grid-cols-12 sm:items-end"
        >
          <div className="space-y-1 sm:col-span-5">
            <Label htmlFor="budget-new-category" className="text-xs text-muted-foreground">
              Categoría
            </Label>
            <Select
              id="budget-new-category"
              disabled={isBusy}
              value={selectedNewCategoryId}
              onChange={(event) => {
                setNewCategoryId(event.target.value);
                if (errorMessage) setErrorMessage(null);
              }}
            >
              {availableCategories.map((category) => (
                <option key={category.id_categoria} value={category.id_categoria}>
                  {category.nombre}
                </option>
              ))}
            </Select>
          </div>

          <div className="space-y-1 sm:col-span-3">
            <Label htmlFor="budget-new-amount" className="text-xs text-muted-foreground">
              Tope mensual
            </Label>
            <Input
              id="budget-new-amount"
              type="text"
              inputMode="decimal"
              placeholder={newCurrency === "USD" ? "Ej. 25" : "Ej. 250000"}
              disabled={isBusy}
              value={newAmount}
              onChange={(event) => {
                setNewAmount(event.target.value);
                if (errorMessage) setErrorMessage(null);
              }}
              className="tabular-nums"
            />
          </div>

          <div className="space-y-1 sm:col-span-2">
            <Label htmlFor="budget-new-currency" className="text-xs text-muted-foreground">
              Moneda
            </Label>
            <Select
              id="budget-new-currency"
              disabled={isBusy}
              value={newCurrency}
              onChange={(event) => setNewCurrency(event.target.value as CurrencyCode)}
            >
              <option value="ARS">ARS</option>
              <option value="USD">USD</option>
            </Select>
          </div>

          <div className="sm:col-span-2">
            <Button
              type="submit"
              size="sm"
              disabled={isBusy || !newAmount.trim()}
              className="min-h-11 w-full sm:h-10 sm:min-h-0"
            >
              {isSaving && !editing ? (
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              ) : (
                <Plus className="h-4 w-4" aria-hidden="true" />
              )}
              Agregar
            </Button>
          </div>
        </form>
      ) : (
        <p className="text-xs text-muted-foreground">
          Todas tus categorías activas ya tienen un presupuesto configurado.
        </p>
      )}

      {errorMessage && (
        <p role="alert" className="flex items-center gap-2 text-xs text-destructive">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {errorMessage}
        </p>
      )}

      {categoryBudgets.length === 0 ? (
        <p className="rounded-lg border border-dashed border-border px-3 py-4 text-center text-sm text-muted-foreground">
          Todavía no definiste presupuestos por categoría.
        </p>
      ) : (
        <ul className="space-y-2" aria-label="Presupuestos por categoría">
          {categoryBudgets.map((item) => {
            const isEditing = editing?.categoriaId === item.categoria_id;
            const isSavingRow = isEditing && isSaving;

            return (
              <li
                key={item.id_presupuesto}
                className={cn(
                  "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2",
                  item.categoria_activa ? "border-border bg-card" : "border-border/70 bg-muted/40",
                )}
              >
                {isEditing ? (
                  <div className="flex min-w-0 flex-1 flex-wrap items-center gap-2">
                    <span className="min-w-24 text-sm font-medium text-foreground">
                      {item.categoria_nombre}
                    </span>
                    <Input
                      aria-label={`Nuevo tope para ${item.categoria_nombre}`}
                      type="text"
                      inputMode="decimal"
                      autoFocus
                      disabled={isSavingRow}
                      value={editing.monto}
                      onChange={(event) =>
                        setEditing({ ...editing, monto: event.target.value })
                      }
                      onKeyDown={handleEditKeyDown}
                      className="h-9 min-w-28 flex-1 text-sm tabular-nums"
                    />
                    <Select
                      aria-label={`Moneda para ${item.categoria_nombre}`}
                      disabled={isSavingRow}
                      value={editing.moneda}
                      onChange={(event) =>
                        setEditing({ ...editing, moneda: event.target.value as CurrencyCode })
                      }
                      className="h-9 w-24 text-sm"
                    >
                      <option value="ARS">ARS</option>
                      <option value="USD">USD</option>
                    </Select>
                    <Button
                      type="button"
                      size="sm"
                      disabled={isSavingRow}
                      onClick={() => void handleSaveEdit()}
                      className="min-h-11 sm:min-h-9"
                    >
                      {isSavingRow ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                      ) : (
                        <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      )}
                      Guardar
                    </Button>
                    <Button
                      type="button"
                      variant="ghost"
                      size="icon"
                      aria-label="Cancelar edición"
                      disabled={isSavingRow}
                      onClick={() => setEditing(null)}
                      className="h-11 w-11 shrink-0 sm:h-9 sm:w-9"
                    >
                      <X className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                ) : (
                  <>
                    <div className="flex min-w-0 flex-1 items-center gap-2">
                      <span
                        className={cn(
                          "truncate text-sm font-medium",
                          item.categoria_activa
                            ? "text-foreground"
                            : "text-muted-foreground line-through",
                        )}
                      >
                        {item.categoria_nombre}
                      </span>
                      {!item.categoria_activa && (
                        <span className="shrink-0 rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                          Inactiva
                        </span>
                      )}
                    </div>

                    <div className="flex shrink-0 items-center gap-1.5">
                      <span className="mr-1 text-sm font-semibold tabular-nums text-foreground">
                        {formatMoney(item.monto, item.moneda)}
                      </span>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        aria-label={`Editar presupuesto de ${item.categoria_nombre}`}
                        title={
                          item.categoria_activa
                            ? "Editar monto o moneda"
                            : "Reactivá la categoría abajo para editar este presupuesto"
                        }
                        disabled={isBusy || !item.categoria_activa}
                        onClick={() => startEdit(item)}
                        className="min-h-11 min-w-11 px-2 text-xs text-muted-foreground hover:text-foreground sm:min-h-9 sm:min-w-0"
                      >
                        <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                        <span className="hidden sm:inline">Editar</span>
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        aria-label={`Quitar presupuesto de ${item.categoria_nombre}`}
                        disabled={isBusy}
                        onClick={() => {
                          if (editing?.categoriaId === item.categoria_id) {
                            setEditing(null);
                          }
                          onRequestDelete(item.categoria_id, item.categoria_nombre);
                        }}
                        className="min-h-11 min-w-11 px-2 text-xs text-muted-foreground hover:text-destructive sm:min-h-9 sm:min-w-0"
                      >
                        <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span className="hidden sm:inline">Quitar</span>
                      </Button>
                    </div>
                  </>
                )}
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}
