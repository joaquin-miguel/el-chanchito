import { useState, type FormEvent } from "react";
import { AlertCircle, Check, Loader2, RotateCcw } from "lucide-react";

import {
  DEFAULT_BUDGET_RULES,
  useSettingsQuery,
  useUpdateSettingsMutation,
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
import { cn } from "@/shared/lib/utils";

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

export function AlertRulesCard() {
  const settingsQuery = useSettingsQuery();
  const updateRules = useUpdateSettingsMutation();

  // `null` means mirror server values directly (avoids effect-driven state synchronization).
  const [rulesDraft, setRulesDraft] = useState<RulesDraft | null>(null);
  const [savedFeedback, setSavedFeedback] = useState(false);

  const settings = settingsQuery.data;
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

  return (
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
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> Cargando…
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
                  disabled={
                    !allRulesValid || !isSumExact || !hasRuleChanges || updateRules.isPending
                  }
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
                <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                {getApiErrorMessage(updateRules.error, "No se pudieron guardar los límites.")}
              </p>
            )}
          </form>
        ) : settingsQuery.error ? (
          <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            {getApiErrorMessage(settingsQuery.error, "No se pudieron cargar los límites.")}
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
