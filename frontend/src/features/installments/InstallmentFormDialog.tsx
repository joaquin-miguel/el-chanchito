import { useState, type FormEvent } from "react";
import { AlertCircle, Loader2, X } from "lucide-react";

import {
  formatCategoryOptionLabel,
  selectSelectableCategories,
  type Category,
} from "@/features/categories";
import {
  getInstallmentErrorMessage,
  type FinancingMode,
  type Installment,
  type InstallmentCreate,
  type InstallmentCurrency,
} from "@/features/installments/api";
import {
  useCreateInstallmentMutation,
  useUpdateInstallmentMutation,
} from "@/features/installments/queries";
import {
  parseOptionalPaymentMethodId,
  PaymentMethodFieldSelect,
  type PaymentMethod,
} from "@/features/payment-methods";
import { Button } from "@/shared/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/shared/components/ui/dialog";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";
import {
  formatYearMonthStartIso,
  getSpanishMonthNames,
  isIsoDateWithinMovementBounds,
  MAX_MOVEMENT_DATE,
  MAX_MOVEMENT_YEAR,
  MIN_MOVEMENT_DATE,
  MIN_MOVEMENT_YEAR,
  parseIsoYearMonth,
  type YearMonth,
} from "@/shared/lib/dates";
import {
  formatMoneyForInput,
  formatPercentageForInput,
  parseMoneyInput,
  parsePercentageInput,
} from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const CONCEPT_MAX_LENGTH = 120;
const MIN_INSTALLMENTS = 1;
const MAX_INSTALLMENTS = 120;

const FINANCING_OPTIONS: readonly { value: FinancingMode; label: string }[] = [
  { value: "interest_free", label: "Sin interés" },
  { value: "interest_rate", label: "Recargo (%)" },
  { value: "real_installment", label: "Cuota real" },
];

interface FormValues {
  concept: string;
  categoryId: string;
  paymentMethodId: string;
  moneda: InstallmentCurrency;
  amount: string;
  count: string;
  firstMonth: number;
  firstYear: string;
  financingMode: FinancingMode;
  interestRate: string;
  realInstallment: string;
  purchaseDate: string;
}

type BuildResult = { ok: true; payload: InstallmentCreate } | { ok: false; error: string };

function buildInstallmentPayload(values: FormValues): BuildResult {
  const concepto = values.concept.trim().replace(/\s+/g, " ");
  if (!concepto) {
    return { ok: false, error: "Ingresá un concepto para la compra en cuotas." };
  }

  const parsedTotal = parseMoneyInput(values.amount);
  if (!parsedTotal.ok) {
    return { ok: false, error: parsedTotal.error };
  }

  const categoriaId = Number.parseInt(values.categoryId, 10);
  if (!Number.isFinite(categoriaId) || categoriaId <= 0) {
    return { ok: false, error: "Elegí una categoría válida." };
  }

  const countRaw = values.count.trim();
  const cantCuotas = Number.parseInt(countRaw, 10);
  if (!/^\d+$/.test(countRaw) || cantCuotas < MIN_INSTALLMENTS || cantCuotas > MAX_INSTALLMENTS) {
    return {
      ok: false,
      error: `La cantidad de cuotas debe estar entre ${MIN_INSTALLMENTS} y ${MAX_INSTALLMENTS}.`,
    };
  }

  const yearRaw = values.firstYear.trim();
  const parsedYear = Number.parseInt(yearRaw, 10);
  if (!/^\d{4}$/.test(yearRaw) || parsedYear < MIN_MOVEMENT_YEAR || parsedYear > MAX_MOVEMENT_YEAR) {
    return {
      ok: false,
      error: `El año de la primera cuota debe estar entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`,
    };
  }

  let tasaInteresPct = "0";
  let montoCuotaReal: string | null = null;

  if (values.financingMode === "interest_rate") {
    const parsedRate = parsePercentageInput(values.interestRate);
    if (!parsedRate.ok) {
      return { ok: false, error: parsedRate.error };
    }
    if (/^0(?:\.0+)?$/.test(parsedRate.value)) {
      return { ok: false, error: "Ingresá un porcentaje mayor a 0 o elegí «Sin interés»." };
    }
    tasaInteresPct = parsedRate.value;
  } else if (values.financingMode === "real_installment") {
    const parsedReal = parseMoneyInput(values.realInstallment);
    if (!parsedReal.ok) {
      return { ok: false, error: parsedReal.error };
    }
    montoCuotaReal = parsedReal.value;
  }

  const fechaCompra = values.purchaseDate.trim() || null;
  if (fechaCompra !== null && !isIsoDateWithinMovementBounds(fechaCompra)) {
    return {
      ok: false,
      error: `La fecha de compra debe estar entre ${MIN_MOVEMENT_YEAR} y ${MAX_MOVEMENT_YEAR}.`,
    };
  }

  return {
    ok: true,
    payload: {
      concepto,
      categoria_id: categoriaId,
      medio_pago_id: parseOptionalPaymentMethodId(values.paymentMethodId),
      monto_total: parsedTotal.value,
      moneda: values.moneda,
      cant_cuotas: cantCuotas,
      mes_primera_cuota: formatYearMonthStartIso({ year: parsedYear, month: values.firstMonth }),
      tasa_interes_pct: tasaInteresPct,
      monto_cuota_real: montoCuotaReal,
      fecha_compra: fechaCompra,
    },
  };
}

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

function InstallmentFormFields({
  installment,
  defaultFirstMonth,
  categories,
  isLoadingCategories,
  paymentMethods,
  isLoadingPaymentMethods,
  onClose,
}: Omit<InstallmentFormDialogProps, "open" | "onOpenChange"> & {
  isLoadingCategories: boolean;
  isLoadingPaymentMethods: boolean;
  onClose: () => void;
}) {
  const createMutation = useCreateInstallmentMutation();
  const updateMutation = useUpdateInstallmentMutation();
  const isEditing = installment !== null;
  const isSubmitting = createMutation.isPending || updateMutation.isPending;

  const initialMonth =
    (installment ? parseIsoYearMonth(installment.mes_primera_cuota) : null) ?? defaultFirstMonth;

  const [values, setValues] = useState<FormValues>(() => ({
    concept: installment?.concepto ?? "",
    categoryId: installment ? String(installment.categoria_id) : "",
    paymentMethodId: installment?.medio_pago_id != null ? String(installment.medio_pago_id) : "",
    moneda: installment?.moneda ?? "ARS",
    amount: installment ? formatMoneyForInput(installment.monto_total) : "",
    count: installment ? String(installment.cant_cuotas) : "3",
    firstMonth: initialMonth.month,
    firstYear: String(initialMonth.year),
    financingMode: installment?.financing_mode ?? "interest_free",
    interestRate:
      installment?.financing_mode === "interest_rate"
        ? formatPercentageForInput(installment.tasa_interes_pct)
        : "",
    realInstallment: installment?.monto_cuota_real
      ? formatMoneyForInput(installment.monto_cuota_real)
      : "",
    purchaseDate: installment?.fecha_compra ?? "",
  }));
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const monthNames = getSpanishMonthNames();
  const selectableCategories = selectSelectableCategories(categories, installment?.categoria_id);
  const effectiveCategoryId =
    values.categoryId ||
    (!isEditing && selectableCategories[0] ? String(selectableCategories[0].id_categoria) : "");

  function updateField<K extends keyof FormValues>(key: K, value: FormValues[K]): void {
    setValues((prev) => ({ ...prev, [key]: value }));
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    setErrorMessage(null);

    const built = buildInstallmentPayload({ ...values, categoryId: effectiveCategoryId });
    if (!built.ok) {
      setErrorMessage(built.error);
      return;
    }

    try {
      if (isEditing) {
        await updateMutation.mutateAsync({ id: installment.id_cuota, payload: built.payload });
      } else {
        await createMutation.mutateAsync(built.payload);
      }
      onClose();
    } catch (error) {
      setErrorMessage(
        getInstallmentErrorMessage(
          error,
          "No se pudo guardar la compra en cuotas. Intentá nuevamente.",
        ),
      );
    }
  }

  return (
    <form onSubmit={(event) => void handleSubmit(event)} className="space-y-4" noValidate>
      {errorMessage && (
        <div
          role="alert"
          className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2 text-sm text-destructive"
        >
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{errorMessage}</span>
        </div>
      )}

      <div className="space-y-1.5">
        <Label htmlFor="installment-concept">Concepto</Label>
        <Input
          id="installment-concept"
          maxLength={CONCEPT_MAX_LENGTH}
          placeholder="Ej. Zapatillas, Heladera, Pasaje aéreo…"
          disabled={isSubmitting}
          value={values.concept}
          onChange={(e) => updateField("concept", e.target.value)}
        />
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="installment-total">Precio contado (total)</Label>
          <Input
            id="installment-total"
            inputMode="decimal"
            autoComplete="off"
            placeholder="0,00"
            disabled={isSubmitting}
            value={values.amount}
            onChange={(e) => updateField("amount", e.target.value)}
            className="tabular-nums"
          />
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="installment-currency">Moneda</Label>
          <Select
            id="installment-currency"
            disabled={isSubmitting}
            value={values.moneda}
            onChange={(e) => updateField("moneda", e.target.value as InstallmentCurrency)}
          >
            <option value="ARS">ARS ($)</option>
            <option value="USD">USD (US$)</option>
          </Select>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="installment-category">Categoría</Label>
          <Select
            id="installment-category"
            disabled={isSubmitting || isLoadingCategories}
            value={effectiveCategoryId}
            onChange={(e) => updateField("categoryId", e.target.value)}
          >
            <option value="" disabled>
              {isLoadingCategories ? "Cargando…" : "Seleccioná una categoría"}
            </option>
            {selectableCategories.map((cat) => (
              <option key={cat.id_categoria} value={cat.id_categoria}>
                {formatCategoryOptionLabel(cat)}
              </option>
            ))}
          </Select>
        </div>

        <div className="space-y-1.5">
          <Label htmlFor="installment-count">Cantidad de cuotas (1–120)</Label>
          <Input
            id="installment-count"
            type="number"
            min={MIN_INSTALLMENTS}
            max={MAX_INSTALLMENTS}
            step={1}
            inputMode="numeric"
            disabled={isSubmitting}
            value={values.count}
            onChange={(e) => updateField("count", e.target.value)}
            className="tabular-nums"
          />
        </div>
      </div>

      <PaymentMethodFieldSelect
        id="installment-payment-method"
        value={values.paymentMethodId}
        onChange={(value) => updateField("paymentMethodId", value)}
        paymentMethods={paymentMethods}
        currentPaymentMethodId={installment?.medio_pago_id}
        disabled={isSubmitting}
        isLoading={isLoadingPaymentMethods}
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <div className="space-y-1.5">
          <Label htmlFor="installment-first-month">Primera cuota</Label>
          <div className="grid grid-cols-5 gap-2">
            <Select
              id="installment-first-month"
              aria-label="Mes de primera cuota"
              disabled={isSubmitting}
              value={values.firstMonth}
              onChange={(e) => updateField("firstMonth", Number(e.target.value))}
              className="col-span-3"
            >
              {monthNames.map((name, idx) => (
                <option key={name} value={idx + 1}>
                  {name}
                </option>
              ))}
            </Select>
            <Input
              aria-label="Año de primera cuota"
              type="number"
              min={MIN_MOVEMENT_YEAR}
              max={MAX_MOVEMENT_YEAR}
              step={1}
              inputMode="numeric"
              disabled={isSubmitting}
              value={values.firstYear}
              onChange={(e) => updateField("firstYear", e.target.value)}
              className="col-span-2 tabular-nums"
            />
          </div>
        </div>

        <div className="space-y-1.5">
          <div className="flex items-center justify-between gap-2">
            <Label htmlFor="installment-purchase-date">
              Fecha compra <span className="font-normal text-muted-foreground">(opc.)</span>
            </Label>
            {values.purchaseDate && (
              <button
                type="button"
                className="inline-flex items-center gap-0.5 text-xs text-muted-foreground hover:text-foreground cursor-pointer"
                disabled={isSubmitting}
                onClick={() => updateField("purchaseDate", "")}
              >
                <X className="h-3 w-3" aria-hidden="true" />
                Quitar
              </button>
            )}
          </div>
          <Input
            id="installment-purchase-date"
            type="date"
            min={MIN_MOVEMENT_DATE}
            max={MAX_MOVEMENT_DATE}
            disabled={isSubmitting}
            value={values.purchaseDate}
            onChange={(e) => updateField("purchaseDate", e.target.value)}
          />
        </div>
      </div>

      <div className="space-y-2.5 rounded-lg border border-border bg-secondary/35 p-3">
        <div className="grid grid-cols-3 gap-1 rounded-md border border-border bg-secondary p-1">
          {FINANCING_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              disabled={isSubmitting}
              onClick={() => updateField("financingMode", option.value)}
              className={cn(
                "rounded px-2 py-1.5 text-xs font-medium transition-colors cursor-pointer",
                values.financingMode === option.value
                  ? "bg-card text-foreground shadow-xs"
                  : "text-muted-foreground hover:text-foreground",
              )}
            >
              {option.label}
            </button>
          ))}
        </div>

        {values.financingMode === "interest_rate" && (
          <div className="space-y-1">
            <Label htmlFor="installment-interest-rate">Recargo total (%)</Label>
            <Input
              id="installment-interest-rate"
              inputMode="decimal"
              autoComplete="off"
              placeholder="Ej. 15,5"
              disabled={isSubmitting}
              value={values.interestRate}
              onChange={(e) => updateField("interestRate", e.target.value)}
              className="tabular-nums"
            />
          </div>
        )}

        {values.financingMode === "real_installment" && (
          <div className="space-y-1">
            <Label htmlFor="installment-real-amount">Cuota exacta del resumen</Label>
            <Input
              id="installment-real-amount"
              inputMode="decimal"
              autoComplete="off"
              placeholder="0,00"
              disabled={isSubmitting}
              value={values.realInstallment}
              onChange={(e) => updateField("realInstallment", e.target.value)}
              className="tabular-nums"
            />
          </div>
        )}
      </div>

      <DialogFooter className="pt-2">
        <Button type="button" variant="outline" disabled={isSubmitting} onClick={onClose}>
          Cancelar
        </Button>
        <Button
          type="submit"
          variant={isEditing ? "default" : "expense"}
          disabled={isSubmitting || isLoadingCategories || isLoadingPaymentMethods}
        >
          {isSubmitting ? (
            <>
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Guardando…
            </>
          ) : isEditing ? (
            "Guardar cambios"
          ) : (
            "Guardar compra"
          )}
        </Button>
      </DialogFooter>
    </form>
  );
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
            onClose={() => onOpenChange(false)}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
