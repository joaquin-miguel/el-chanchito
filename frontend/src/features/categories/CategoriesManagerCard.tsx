import { useState, type FormEvent, type KeyboardEvent } from "react";
import { AlertCircle, Check, EyeOff, Loader2, Pencil, Plus, RotateCcw, X } from "lucide-react";

import {
  CATEGORY_NAME_MAX_LENGTH,
  useCategoriesQuery,
  useCreateCategoryMutation,
  useUpdateCategoryMutation,
  type Category,
} from "@/features/categories";
import { getApiErrorMessage } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import { cn } from "@/shared/lib/utils";

function normalizeName(raw: string): string {
  return raw.trim().replace(/\s+/g, " ");
}

export function CategoriesManagerCard() {
  const categoriesQuery = useCategoriesQuery();
  const createMutation = useCreateCategoryMutation();
  const updateMutation = useUpdateCategoryMutation();

  const [newName, setNewName] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [editingName, setEditingName] = useState("");
  const [pendingCategoryId, setPendingCategoryId] = useState<number | null>(null);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const categories = categoriesQuery.data ?? [];
  const activeCategories = categories.filter((category) => category.activa);
  const inactiveCategories = categories.filter((category) => !category.activa);
  const canDeactivate = activeCategories.length > 1;
  const isBusy = createMutation.isPending || updateMutation.isPending;

  async function handleCreate(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const normalized = normalizeName(newName);
    if (!normalized) {
      setErrorMessage("Ingresá un nombre para la nueva categoría.");
      return;
    }

    try {
      await createMutation.mutateAsync({ nombre: normalized });
      setNewName("");
    } catch (error) {
      setErrorMessage(getApiErrorMessage(error, "No se pudo crear la categoría."));
    }
  }

  function startEditing(category: Category): void {
    setErrorMessage(null);
    setEditingId(category.id_categoria);
    setEditingName(category.nombre);
  }

  function cancelEditing(): void {
    setEditingId(null);
    setEditingName("");
  }

  async function handleSaveRename(category: Category): Promise<void> {
    setErrorMessage(null);
    const normalized = normalizeName(editingName);
    if (!normalized) {
      setErrorMessage("El nombre de la categoría no puede quedar vacío.");
      return;
    }
    if (normalized === category.nombre) {
      cancelEditing();
      return;
    }

    setPendingCategoryId(category.id_categoria);
    try {
      await updateMutation.mutateAsync({
        id: category.id_categoria,
        payload: { nombre: normalized },
      });
      cancelEditing();
    } catch (error) {
      setErrorMessage(getApiErrorMessage(error, "No se pudo renombrar la categoría."));
    } finally {
      setPendingCategoryId(null);
    }
  }

  function handleEditKeyDown(event: KeyboardEvent<HTMLInputElement>, category: Category): void {
    if (event.key === "Escape") {
      event.preventDefault();
      cancelEditing();
    } else if (event.key === "Enter") {
      event.preventDefault();
      void handleSaveRename(category);
    }
  }

  async function handleToggleActive(category: Category): Promise<void> {
    setErrorMessage(null);
    const nextActive = !category.activa;
    if (!nextActive && !canDeactivate) {
      setErrorMessage("Debe quedar al menos una categoría activa.");
      return;
    }

    setPendingCategoryId(category.id_categoria);
    try {
      await updateMutation.mutateAsync({
        id: category.id_categoria,
        payload: { activa: nextActive },
      });
      if (editingId === category.id_categoria) {
        cancelEditing();
      }
    } catch (error) {
      setErrorMessage(
        getApiErrorMessage(
          error,
          nextActive
            ? "No se pudo reactivar la categoría."
            : "No se pudo desactivar la categoría.",
        ),
      );
    } finally {
      setPendingCategoryId(null);
    }
  }

  function renderCategoryRow(category: Category) {
    const isEditing = editingId === category.id_categoria;
    const isRowPending = pendingCategoryId === category.id_categoria && updateMutation.isPending;

    return (
      <li
        key={category.id_categoria}
        className={cn(
          "flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2",
          category.activa ? "border-border bg-card" : "border-border/70 bg-muted/40",
        )}
      >
        {isEditing ? (
          <div className="flex min-w-0 flex-1 items-center gap-2">
            <Input
              aria-label={`Nuevo nombre para ${category.nombre}`}
              autoFocus
              maxLength={CATEGORY_NAME_MAX_LENGTH}
              disabled={isRowPending}
              value={editingName}
              onChange={(event) => setEditingName(event.target.value)}
              onKeyDown={(event) => handleEditKeyDown(event, category)}
              className="h-9 flex-1 text-sm"
            />
            <Button
              type="button"
              size="sm"
              disabled={isRowPending}
              onClick={() => void handleSaveRename(category)}
              className="min-h-11 sm:min-h-9"
            >
              {isRowPending ? (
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
              disabled={isRowPending}
              onClick={cancelEditing}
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
                  category.activa ? "text-foreground" : "text-muted-foreground line-through",
                )}
              >
                {category.nombre}
              </span>
              {!category.activa && (
                <span className="shrink-0 rounded-full bg-secondary px-2 py-0.5 text-[11px] font-medium text-muted-foreground">
                  Inactiva
                </span>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-1">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                aria-label={`Renombrar ${category.nombre}`}
                disabled={isBusy}
                onClick={() => startEditing(category)}
                className="min-h-11 min-w-11 px-2.5 text-xs text-muted-foreground hover:text-foreground sm:min-h-9 sm:min-w-0"
              >
                <Pencil className="h-3.5 w-3.5" aria-hidden="true" />
                <span className="hidden sm:inline">Renombrar</span>
              </Button>

              {category.activa ? (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  aria-label={`Desactivar ${category.nombre}`}
                  title={
                    canDeactivate
                      ? "Oculta la categoría en nuevas cargas sin alterar el historial"
                      : "Debe quedar al menos una categoría activa"
                  }
                  disabled={isBusy || !canDeactivate}
                  onClick={() => void handleToggleActive(category)}
                  className="min-h-11 min-w-11 px-2.5 text-xs text-muted-foreground hover:text-destructive sm:min-h-9 sm:min-w-0"
                >
                  {isRowPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <EyeOff className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  <span className="hidden sm:inline">Desactivar</span>
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  aria-label={`Reactivar ${category.nombre}`}
                  disabled={isBusy}
                  onClick={() => void handleToggleActive(category)}
                  className="min-h-11 px-3 text-xs sm:min-h-9 sm:px-2.5"
                >
                  {isRowPending ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  ) : (
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  )}
                  Reactivar
                </Button>
              )}
            </div>
          </>
        )}
      </li>
    );
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
        <div>
          <CardTitle className="text-base">Categorías de gastos</CardTitle>
          <CardDescription>
            Creá, renombrá o desactivá categorías sin perder el historial de movimientos ni
            análisis.
          </CardDescription>
        </div>
        {categories.length > 0 && (
          <span className="rounded-full bg-secondary px-2.5 py-1 text-xs font-medium tabular-nums text-muted-foreground">
            {activeCategories.length} {activeCategories.length === 1 ? "activa" : "activas"}
            {inactiveCategories.length > 0
              ? ` · ${inactiveCategories.length} ${inactiveCategories.length === 1 ? "inactiva" : "inactivas"}`
              : ""}
          </span>
        )}
      </CardHeader>

      <CardContent className="space-y-4">
        <form onSubmit={(event) => void handleCreate(event)} className="flex flex-col gap-2 sm:flex-row">
          <div className="flex-1">
            <Label htmlFor="new-category-name" className="sr-only">
              Nueva categoría
            </Label>
            <Input
              id="new-category-name"
              type="text"
              maxLength={CATEGORY_NAME_MAX_LENGTH}
              placeholder="Nueva categoría (ej. Mascotas, Gimnasio…)"
              disabled={isBusy}
              value={newName}
              onChange={(event) => {
                setNewName(event.target.value);
                if (errorMessage) setErrorMessage(null);
              }}
            />
          </div>
          <Button type="submit" size="sm" disabled={isBusy || !normalizeName(newName)} className="sm:h-10 sm:px-4">
            {createMutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <Plus className="h-4 w-4" aria-hidden="true" />
            )}
            Agregar
          </Button>
        </form>

        {(errorMessage || categoriesQuery.error) && (
          <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {errorMessage ??
              getApiErrorMessage(categoriesQuery.error, "No se pudieron cargar las categorías.")}
          </p>
        )}

        {categoriesQuery.isLoading ? (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Cargando categorías…
          </p>
        ) : (
          <div className="space-y-4">
            <ul className="space-y-2" aria-label="Categorías activas">
              {activeCategories.map(renderCategoryRow)}
            </ul>

            {inactiveCategories.length > 0 && (
              <div className="space-y-2 border-t border-border pt-3">
                <p className="text-xs font-medium text-muted-foreground">
                  Desactivadas ({inactiveCategories.length}) — ocultas en nuevas cargas y Telegram
                </p>
                <ul className="space-y-2" aria-label="Categorías desactivadas">
                  {inactiveCategories.map(renderCategoryRow)}
                </ul>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
