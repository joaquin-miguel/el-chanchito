import { useEffect, useRef, useState, type FormEvent } from "react";
import { AlertCircle, AlertTriangle, Check, Loader2, RefreshCw, RotateCcw } from "lucide-react";
import { useLocation } from "react-router-dom";

import { BudgetsManagerCard } from "@/features/budgets/BudgetsManagerCard";
import { CategoriesManagerCard } from "@/features/categories/CategoriesManagerCard";
import { PaymentMethodsManagerCard } from "@/features/payment-methods";
import {
  DOLLAR_RATE_LABELS,
  RATE_SOURCE_LABELS,
  useRatesOverviewQuery,
  useRefreshRatesMutation,
} from "@/features/rates";
import {
  DEFAULT_BUDGET_RULES,
  useSettingsQuery,
  useUpdateSettingsMutation,
  type ReferenceDollar,
} from "@/features/settings/api";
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
import { formatArtDateTime, formatDisplayDate } from "@/shared/lib/dates";
import { formatRate } from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

const DOLLAR_OPTIONS: readonly { value: ReferenceDollar; label: string; hint: string }[] = [
  { value: "mep", label: "Dólar MEP", hint: "Cotización financiera (bolsa)." },
  { value: "oficial", label: "Dólar Oficial", hint: "Referencia bancaria oficial." },
];

const REQUIRED_RULES_SUM = 100;

interface RulesDraft {
  fixed: string;
  variable: string;
  savings: string;
}

function parsePctInput(raw: string): number | null {
  const trimmed = raw.trim();
  if (!/^\d{1,3}$/.test(trimmed)) return null;
  const parsed = Number.parseInt(trimmed, 10);
  if (parsed < 0 || parsed > 100) return null;
  return parsed;
}

export function SettingsPage() {
  const { hash } = useLocation();
  const scrolledHashRef = useRef<string | null>(null);
  const settingsQuery = useSettingsQuery();
  const updateDollar = useUpdateSettingsMutation();
  const updateRules = useUpdateSettingsMutation();
  const ratesQuery = useRatesOverviewQuery();
  const refreshRates = useRefreshRatesMutation();

  // Wait for cards above `#presupuestos` to settle before scrolling once per hash navigation.
  useEffect(() => {
    if (!hash) {
      scrolledHashRef.current = null;
      return;
    }
    if (ratesQuery.isLoading || scrolledHashRef.current === hash) return;
    const element = document.getElementById(hash.slice(1));
    if (element) {
      scrolledHashRef.current = hash;
      element.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }, [hash, ratesQuery.isLoading]);

  // `null` means mirror server values directly (avoids effect-driven state synchronization).
  const [rulesDraft, setRulesDraft] = useState<RulesDraft | null>(null);
  const [savedFeedback, setSavedFeedback] = useState(false);

  const settings = settingsQuery.data;
  const activeReference = settings?.dolar_referencia;
  const persistedFixed = settings?.regla_fijos_pct ?? DEFAULT_BUDGET_RULES.regla_fijos_pct;
  const persistedVariable =
    settings?.regla_variables_pct ?? DEFAULT_BUDGET_RULES.regla_variables_pct;
  const persistedSavings = settings?.regla_ahorro_pct ?? DEFAULT_BUDGET_RULES.regla_ahorro_pct;

  const currentDraft: RulesDraft = rulesDraft ?? {
    fixed: String(persistedFixed),
    variable: String(persistedVariable),
    savings: String(persistedSavings),
  };

  const parsedFixed = parsePctInput(currentDraft.fixed);
  const parsedVariable = parsePctInput(currentDraft.variable);
  const parsedSavings = parsePctInput(currentDraft.savings);
  const allRulesValid = parsedFixed !== null && parsedVariable !== null && parsedSavings !== null;
  const rulesSum = allRulesValid ? parsedFixed + parsedVariable + parsedSavings : null;
  const isSumExact = rulesSum === REQUIRED_RULES_SUM;
  const hasRuleChanges =
    allRulesValid &&
    (parsedFixed !== persistedFixed ||
      parsedVariable !== persistedVariable ||
      parsedSavings !== persistedSavings);
  const isDefaultDraft =
    parsedFixed === DEFAULT_BUDGET_RULES.regla_fijos_pct &&
    parsedVariable === DEFAULT_BUDGET_RULES.regla_variables_pct &&
    parsedSavings === DEFAULT_BUDGET_RULES.regla_ahorro_pct;

  function handleRuleChange(field: keyof RulesDraft, value: string): void {
    setSavedFeedback(false);
    setRulesDraft({ ...currentDraft, [field]: value });
  }

  function handleResetDefaults(): void {
    setSavedFeedback(false);
    setRulesDraft({
      fixed: String(DEFAULT_BUDGET_RULES.regla_fijos_pct),
      variable: String(DEFAULT_BUDGET_RULES.regla_variables_pct),
      savings: String(DEFAULT_BUDGET_RULES.regla_ahorro_pct),
    });
  }

  function handleSaveRules(event: FormEvent<HTMLFormElement>): void {
    event.preventDefault();
    if (!allRulesValid || !isSumExact || !hasRuleChanges) return;
    setSavedFeedback(false);
    updateRules.mutate(
      {
        regla_fijos_pct: parsedFixed,
        regla_variables_pct: parsedVariable,
        regla_ahorro_pct: parsedSavings,
      },
      {
        onSuccess: () => {
          setRulesDraft(null);
          setSavedFeedback(true);
        },
      },
    );
  }

  const rates = ratesQuery.data?.items ?? [];
  const hasFallback = rates.some((quote) => quote.is_fallback);
  // Ignore a stale manual-refresh error once the background query later succeeds.
  const activeRefreshError =
    refreshRates.isError && refreshRates.submittedAt > ratesQuery.dataUpdatedAt
      ? refreshRates.error
      : null;
  const ratesError = activeRefreshError ?? ratesQuery.error;

  return (
    <div className="space-y-6">
      <header className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">Configuración</h1>
        <p className="text-sm text-muted-foreground">
          Dólar de referencia, límites de alerta, categorías y estado de cotizaciones (DolarAPI).
          {settings?.updated_at
            ? ` Último cambio: ${formatArtDateTime(settings.updated_at)} (ART).`
            : ""}
        </p>
      </header>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Dólar de referencia</CardTitle>
          <CardDescription>Se usa por defecto en cotizaciones, análisis y viajes.</CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {settingsQuery.isLoading ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> Cargando…
            </p>
          ) : activeReference ? (
            <div className="grid gap-3 sm:grid-cols-2">
              {DOLLAR_OPTIONS.map((option) => {
                const selected = activeReference === option.value;
                return (
                  <button
                    key={option.value}
                    type="button"
                    aria-pressed={selected}
                    disabled={updateDollar.isPending}
                    onClick={() => {
                      if (!selected) updateDollar.mutate({ dolar_referencia: option.value });
                    }}
                    className={cn(
                      "flex flex-col items-start gap-1 rounded-lg border p-4 text-left transition-colors",
                      selected
                        ? "border-primary bg-accent/50"
                        : "border-border hover:bg-secondary/60",
                    )}
                  >
                    <div className="flex w-full items-center justify-between">
                      <span className="text-sm font-semibold">{option.label}</span>
                      {selected && (
                        <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-medium text-primary">
                          <Check className="h-3 w-3" /> Activo
                        </span>
                      )}
                    </div>
                    <span className="text-xs text-muted-foreground">{option.hint}</span>
                  </button>
                );
              })}
            </div>
          ) : null}

          {(settingsQuery.error || updateDollar.error) && (
            <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {getApiErrorMessage(
                updateDollar.error ?? settingsQuery.error,
                "No se pudo guardar la preferencia.",
              )}
            </p>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="text-base">Límites de alerta en Inicio</CardTitle>
            <CardDescription>
              Definí tus porcentajes sobre el ingreso mensual (los 3 deben sumar exactamente 100%).
            </CardDescription>
          </div>
          {settings && !isDefaultDraft && (
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={updateRules.isPending}
              onClick={handleResetDefaults}
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              40 / 40 / 20
            </Button>
          )}
        </CardHeader>
        <CardContent>
          {settingsQuery.isLoading ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> Cargando…
            </p>
          ) : settings ? (
            <form onSubmit={handleSaveRules} className="space-y-4">
              <div className="grid gap-4 sm:grid-cols-3">
                <div className="space-y-1.5">
                  <Label htmlFor="regla-fijos-pct">Gasto fijo máximo (%)</Label>
                  <Input
                    id="regla-fijos-pct"
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={100}
                    step={1}
                    value={currentDraft.fixed}
                    onChange={(event) => handleRuleChange("fixed", event.target.value)}
                    disabled={updateRules.isPending}
                    className="tabular-nums"
                  />
                  <p className="text-xs text-muted-foreground">
                    Rojo suave si fijos + cuotas superan este %.
                  </p>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="regla-variables-pct">Gasto variable máximo (%)</Label>
                  <Input
                    id="regla-variables-pct"
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={100}
                    step={1}
                    value={currentDraft.variable}
                    onChange={(event) => handleRuleChange("variable", event.target.value)}
                    disabled={updateRules.isPending}
                    className="tabular-nums"
                  />
                  <p className="text-xs text-muted-foreground">
                    Rojo suave si los variables superan este %.
                  </p>
                </div>

                <div className="space-y-1.5">
                  <Label htmlFor="regla-ahorro-pct">Objetivo de ahorro (%)</Label>
                  <Input
                    id="regla-ahorro-pct"
                    type="number"
                    inputMode="numeric"
                    min={0}
                    max={100}
                    step={1}
                    value={currentDraft.savings}
                    onChange={(event) => handleRuleChange("savings", event.target.value)}
                    disabled={updateRules.isPending}
                    className="tabular-nums"
                  />
                  <p className="text-xs text-muted-foreground">
                    Verde si el sobrante es igual o mayor a este %.
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3">
                <p
                  role={allRulesValid && !isSumExact ? "alert" : undefined}
                  className={cn(
                    "text-sm font-medium tabular-nums",
                    !allRulesValid || !isSumExact ? "text-expense" : "text-income",
                  )}
                >
                  {!allRulesValid
                    ? "Ingresá porcentajes enteros entre 0 y 100."
                    : isSumExact
                      ? `Suma total: ${rulesSum}%`
                      : `Suma total: ${rulesSum}% (debe ser exactamente 100%)`}
                </p>

                <div className="flex items-center gap-3">
                  {savedFeedback && !hasRuleChanges && (
                    <span className="inline-flex items-center gap-1 text-xs font-medium text-income">
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                      Guardado
                    </span>
                  )}
                  <Button
                    type="submit"
                    size="sm"
                    disabled={!allRulesValid || !isSumExact || !hasRuleChanges || updateRules.isPending}
                  >
                    {updateRules.isPending && (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    )}
                    Guardar límites
                  </Button>
                </div>
              </div>

              {updateRules.error && (
                <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
                  <AlertCircle className="h-4 w-4 shrink-0" />
                  {getApiErrorMessage(updateRules.error, "No se pudieron guardar los límites.")}
                </p>
              )}
            </form>
          ) : settingsQuery.error ? (
            <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {getApiErrorMessage(settingsQuery.error, "No se pudieron cargar los límites.")}
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-center justify-between gap-3">
          <div>
            <CardTitle className="text-base">Cotizaciones USD</CardTitle>
            <CardDescription>Caché de 5 min, snapshot diario y fallback automático.</CardDescription>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={refreshRates.isPending || ratesQuery.isLoading}
            onClick={() => refreshRates.mutate()}
          >
            <RefreshCw className={cn("h-4 w-4", refreshRates.isPending && "animate-spin")} />
            Actualizar
          </Button>
        </CardHeader>

        <CardContent className="space-y-4">
          {hasFallback && (
            <div
              role="status"
              className="flex items-start gap-2 rounded-md border border-warning/35 bg-warning/10 px-3 py-2 text-sm text-warning"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              DolarAPI no respondió. Se muestra el último snapshot guardado en la base.
            </div>
          )}

          {ratesError && (
            <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
              <AlertCircle className="h-4 w-4 shrink-0" />
              {getApiErrorMessage(ratesError, "No hay cotizaciones disponibles.")}
            </p>
          )}

          {ratesQuery.isLoading ? (
            <p className="flex items-center gap-2 text-sm text-muted-foreground">
              <Loader2 className="h-4 w-4 animate-spin" /> Consultando cotizaciones…
            </p>
          ) : (
            <div className="grid gap-3 sm:grid-cols-2">
              {rates.map((quote) => (
                <div
                  key={quote.tipo}
                  className={cn(
                    "space-y-3 rounded-lg border p-4",
                    quote.tipo === activeReference
                      ? "border-primary/40 bg-accent/50"
                      : "border-border",
                  )}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold">{DOLLAR_RATE_LABELS[quote.tipo]}</span>
                    <span
                      className={cn(
                        "rounded-full px-2 py-0.5 text-[11px] font-medium",
                        quote.is_fallback
                          ? "bg-warning/15 text-warning"
                          : "bg-secondary text-muted-foreground",
                      )}
                    >
                      {RATE_SOURCE_LABELS[quote.source]}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 gap-3 tabular-nums">
                    <div>
                      <p className="text-xs text-muted-foreground">Compra</p>
                      <p className="text-lg font-semibold">
                        {quote.compra ? formatRate(quote.compra) : "—"}
                      </p>
                    </div>
                    <div>
                      <p className="text-xs text-muted-foreground">Venta</p>
                      <p className="text-lg font-semibold">{formatRate(quote.venta)}</p>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">
                    Snapshot {formatDisplayDate(quote.fecha)} ·{" "}
                    {formatArtDateTime(quote.actualizado_en)}
                  </p>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      <BudgetsManagerCard />

      <PaymentMethodsManagerCard />

      <CategoriesManagerCard />
    </div>
  );
}
