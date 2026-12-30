import { ArrowRight, CalendarClock, Loader2 } from "lucide-react";
import { Link } from "react-router-dom";

import { toConsolidatedArsCents, type MonthlySummary } from "@/features/analytics";
import {
  formatMaskedCents,
  formatSharePercent,
  MASKED_AMOUNT,
} from "@/features/dashboard/summary-flow";
import { Card, CardContent } from "@/shared/components/ui/card";
import { formatCents, parseAmountToCents, type CurrencyCode } from "@/shared/lib/money";
import { getAnalyticsTabPath } from "@/shared/lib/routes";
import { cn } from "@/shared/lib/utils";

interface NextMonthForecastCardProps {
  currentSummary: MonthlySummary | undefined;
  nextSummary: MonthlySummary | undefined;
  nextMonthLabel: string;
  fixedRulePct: number | null;
  isLoading: boolean;
  isError: boolean;
  masked: boolean;
}

interface ResolvedCommitted {
  currency: CurrencyCode;
  committedCents: bigint;
  fixedCents: bigint;
  installmentsCents: bigint;
  isZero: boolean;
}

type IncomeReference =
  | { kind: "ready"; cents: bigint }
  | { kind: "none" }
  | { kind: "unvalued" };

type PressureTone = "comfortable" | "warning" | "exceeded" | "neutral" | "muted";

type PreparedNextMonthForecast =
  | { kind: "empty" }
  | {
      kind: "unvalued";
      nextArsCents: bigint;
      nextUsdCents: bigint;
    }
  | {
      kind: "ready";
      currency: CurrencyCode;
      nextCommittedCents: bigint;
      nextFixedCents: bigint;
      nextInstallmentsCents: bigint;
      deltaCents: bigint;
      deltaPctLabel: string | null;
      incomeStatus: "ready" | "none" | "unvalued";
      marginCents: bigint | null;
      pressurePctLabel: string | null;
      pressureTone: PressureTone;
      exceedsIncome: boolean;
      fixedRulePct: number | null;
    };

/** Format signed percentage variation (`"+8,2%"`, `"-12%"`, `"+<0,1%"`) strictly in `bigint`. */
function formatSignedDeltaPercent(deltaCents: bigint, baseCents: bigint): string | null {
  if (baseCents <= 0n || deltaCents === 0n) {
    return null;
  }
  const isNegative = deltaCents < 0n;
  const absDelta = isNegative ? -deltaCents : deltaCents;
  const tenths = (absDelta * 1_000n + baseCents / 2n) / baseCents;
  const sign = isNegative ? "-" : "+";
  if (tenths === 0n) {
    return `${sign}<0,1%`;
  }
  const whole = tenths / 10n;
  const frac = tenths % 10n;
  return frac === 0n ? `${sign}${whole}%` : `${sign}${whole},${frac}%`;
}

function formatSignedMaskedDelta(
  deltaCents: bigint,
  currency: CurrencyCode,
  masked: boolean,
): string {
  if (deltaCents === 0n) {
    return "Sin cambios";
  }
  const sign = deltaCents > 0n ? "+" : "-";
  if (masked) {
    return `${sign}${MASKED_AMOUNT[currency]}`;
  }
  const absCents = deltaCents < 0n ? -deltaCents : deltaCents;
  return `${sign}${formatCents(absCents, currency)}`;
}

/**
 * Resolve strictly `fijos + cuotas` for one month independently from incomes/variables,
 * reconciling to backend `total_egresos_ars_eq - gastos_variables_ars` with zero 1-cent drift.
 */
function resolveCommittedOnly(summary: MonthlySummary): ResolvedCommitted | null {
  const fixedArs = parseAmountToCents(summary.gastos_fijos_ars);
  const fixedUsd = parseAmountToCents(summary.gastos_fijos_usd);
  const instArs = parseAmountToCents(summary.cuotas_ars);
  const instUsd = parseAmountToCents(summary.cuotas_usd);
  const hasArs = fixedArs > 0n || instArs > 0n;
  const hasUsd = fixedUsd > 0n || instUsd > 0n;

  if (!hasArs && !hasUsd) {
    return {
      currency: "ARS",
      committedCents: 0n,
      fixedCents: 0n,
      installmentsCents: 0n,
      isZero: true,
    };
  }

  if (summary.cotizacion_usd !== null && summary.total_egresos_ars_eq !== null) {
    const rawCommitted =
      parseAmountToCents(summary.total_egresos_ars_eq) -
      parseAmountToCents(summary.gastos_variables_ars);
    const committedCents = rawCommitted > 0n ? rawCommitted : 0n;
    const hasFixed = fixedArs > 0n || fixedUsd > 0n;
    const hasInst = instArs > 0n || instUsd > 0n;
    let fixedCents: bigint;
    let installmentsCents: bigint;

    if (!hasFixed) {
      fixedCents = 0n;
      installmentsCents = committedCents;
    } else if (!hasInst) {
      fixedCents = committedCents;
      installmentsCents = 0n;
    } else {
      const convertedFixed = toConsolidatedArsCents(
        summary.gastos_fijos_ars,
        summary.gastos_fijos_usd,
        summary.cotizacion_usd,
      );
      fixedCents = convertedFixed > committedCents ? committedCents : convertedFixed;
      installmentsCents = committedCents - fixedCents;
    }

    return {
      currency: "ARS",
      committedCents,
      fixedCents,
      installmentsCents,
      isZero: false,
    };
  }

  if (!hasUsd) {
    return {
      currency: "ARS",
      committedCents: fixedArs + instArs,
      fixedCents: fixedArs,
      installmentsCents: instArs,
      isZero: false,
    };
  }

  if (!hasArs) {
    return {
      currency: "USD",
      committedCents: fixedUsd + instUsd,
      fixedCents: fixedUsd,
      installmentsCents: instUsd,
      isZero: false,
    };
  }

  return null;
}

/** Resolve current-month income in `currency` without dropping unvalued USD flows silently. */
function resolveCurrentIncomeInCurrency(
  summary: MonthlySummary,
  currency: CurrencyCode,
): IncomeReference {
  const incomeArs = parseAmountToCents(summary.ingresos_ars);
  const incomeUsd = parseAmountToCents(summary.ingresos_usd);
  if (incomeArs <= 0n && incomeUsd <= 0n) {
    return { kind: "none" };
  }

  if (currency === "ARS") {
    if (incomeUsd === 0n) {
      return { kind: "ready", cents: incomeArs };
    }
    if (summary.cotizacion_usd !== null && summary.total_ingresos_ars_eq !== null) {
      return { kind: "ready", cents: parseAmountToCents(summary.total_ingresos_ars_eq) };
    }
    return { kind: "unvalued" };
  }

  if (incomeArs === 0n) {
    return { kind: "ready", cents: incomeUsd };
  }
  return { kind: "unvalued" };
}

function resolveComparableCommittedPair(
  currentCommitted: ResolvedCommitted | null,
  nextCommitted: ResolvedCommitted | null,
): {
  currency: CurrencyCode;
  currentCommittedCents: bigint;
  nextCommittedCents: bigint;
  nextFixedCents: bigint;
  nextInstallmentsCents: bigint;
} | null {
  if (currentCommitted === null || nextCommitted === null) {
    return null;
  }

  if (currentCommitted.currency === nextCommitted.currency) {
    return {
      currency: nextCommitted.currency,
      currentCommittedCents: currentCommitted.committedCents,
      nextCommittedCents: nextCommitted.committedCents,
      nextFixedCents: nextCommitted.fixedCents,
      nextInstallmentsCents: nextCommitted.installmentsCents,
    };
  }

  if (currentCommitted.isZero) {
    return {
      currency: nextCommitted.currency,
      currentCommittedCents: 0n,
      nextCommittedCents: nextCommitted.committedCents,
      nextFixedCents: nextCommitted.fixedCents,
      nextInstallmentsCents: nextCommitted.installmentsCents,
    };
  }

  if (nextCommitted.isZero) {
    return {
      currency: currentCommitted.currency,
      currentCommittedCents: currentCommitted.committedCents,
      nextCommittedCents: 0n,
      nextFixedCents: 0n,
      nextInstallmentsCents: 0n,
    };
  }

  return null;
}

function prepareNextMonthForecast(
  currentSummary: MonthlySummary,
  nextSummary: MonthlySummary,
  fixedRulePct: number | null,
): PreparedNextMonthForecast {
  const pair = resolveComparableCommittedPair(
    resolveCommittedOnly(currentSummary),
    resolveCommittedOnly(nextSummary),
  );

  if (pair === null) {
    const nextArsCents =
      parseAmountToCents(nextSummary.gastos_fijos_ars) + parseAmountToCents(nextSummary.cuotas_ars);
    const nextUsdCents =
      parseAmountToCents(nextSummary.gastos_fijos_usd) + parseAmountToCents(nextSummary.cuotas_usd);
    if (nextArsCents === 0n && nextUsdCents === 0n) {
      return { kind: "empty" };
    }
    return { kind: "unvalued", nextArsCents, nextUsdCents };
  }

  if (pair.nextCommittedCents === 0n && pair.currentCommittedCents === 0n) {
    return { kind: "empty" };
  }

  const deltaCents = pair.nextCommittedCents - pair.currentCommittedCents;
  const deltaPctLabel = formatSignedDeltaPercent(deltaCents, pair.currentCommittedCents);
  const incomeRef = resolveCurrentIncomeInCurrency(currentSummary, pair.currency);

  if (incomeRef.kind !== "ready") {
    return {
      kind: "ready",
      currency: pair.currency,
      nextCommittedCents: pair.nextCommittedCents,
      nextFixedCents: pair.nextFixedCents,
      nextInstallmentsCents: pair.nextInstallmentsCents,
      deltaCents,
      deltaPctLabel,
      incomeStatus: incomeRef.kind,
      marginCents: null,
      pressurePctLabel: null,
      pressureTone: "muted",
      exceedsIncome: false,
      fixedRulePct,
    };
  }

  const marginCents = incomeRef.cents - pair.nextCommittedCents;
  const exceedsIncome = pair.nextCommittedCents > incomeRef.cents;
  const exceedsFixedRule =
    fixedRulePct !== null &&
    pair.nextCommittedCents * 100n > incomeRef.cents * BigInt(fixedRulePct);

  const pressureBoundary = exceedsIncome
    ? { limitPct: 100, kind: "exceeded" as const }
    : exceedsFixedRule && fixedRulePct !== null
      ? { limitPct: fixedRulePct, kind: "exceeded" as const }
      : undefined;

  const pressurePctLabel = formatSharePercent(
    pair.nextCommittedCents,
    incomeRef.cents,
    pressureBoundary,
  );

  // Stay neutral while persisted settings load so custom fixed-rule thresholds never flash green.
  const pressureTone: PressureTone = exceedsIncome
    ? "exceeded"
    : fixedRulePct === null
      ? "neutral"
      : exceedsFixedRule
        ? "warning"
        : "comfortable";

  return {
    kind: "ready",
    currency: pair.currency,
    nextCommittedCents: pair.nextCommittedCents,
    nextFixedCents: pair.nextFixedCents,
    nextInstallmentsCents: pair.nextInstallmentsCents,
    deltaCents,
    deltaPctLabel,
    incomeStatus: "ready",
    marginCents,
    pressurePctLabel,
    pressureTone,
    exceedsIncome,
    fixedRulePct,
  };
}

function MaskedAmountSpan({ value, masked }: { value: string; masked: boolean }) {
  if (!masked) {
    return <>{value}</>;
  }
  return (
    <>
      <span aria-hidden="true">{value}</span>
      <span className="sr-only">Monto oculto</span>
    </>
  );
}

const FORECAST_PATH = getAnalyticsTabPath("forecast");

const PRESSURE_TONE_CLASS: Record<PressureTone, string> = {
  comfortable: "text-income",
  warning: "text-warning",
  exceeded: "text-expense",
  neutral: "text-foreground",
  muted: "text-muted-foreground",
};

export function NextMonthForecastCard({
  currentSummary,
  nextSummary,
  nextMonthLabel,
  fixedRulePct,
  isLoading,
  isError,
  masked,
}: NextMonthForecastCardProps) {
  if (isLoading) {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 px-3 py-3 text-xs text-muted-foreground sm:px-4">
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          <span>Calculando previsión de {nextMonthLabel}…</span>
        </CardContent>
      </Card>
    );
  }

  if (isError) {
    // If currentSummary itself failed, DashboardPage already renders the main error banner.
    if (!currentSummary) {
      return null;
    }
    return (
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-2 p-3 text-xs sm:px-4 sm:py-3.5">
          <span className="text-muted-foreground">
            No se pudo cargar la previsión de {nextMonthLabel}.
          </span>
          <Link
            to={FORECAST_PATH}
            className="inline-flex items-center gap-1 font-medium text-foreground transition-colors hover:text-primary"
          >
            Ver proyección
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </CardContent>
      </Card>
    );
  }

  if (!currentSummary || !nextSummary) {
    return null;
  }

  const forecast = prepareNextMonthForecast(currentSummary, nextSummary, fixedRulePct);

  return (
    <Card
      className={cn(
        forecast.kind === "ready" &&
          forecast.exceedsIncome &&
          "border-expense/35 bg-expense/[0.04]",
      )}
    >
      <CardContent className="space-y-2.5 p-3 sm:px-4 sm:py-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="inline-flex items-center gap-1.5 font-sans text-xs font-medium text-muted-foreground">
            <CalendarClock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>Próximo mes · {nextMonthLabel}</span>
          </h2>
          <Link
            to={FORECAST_PATH}
            className="inline-flex items-center gap-1 text-xs font-medium text-muted-foreground transition-colors hover:text-foreground focus-visible:rounded-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Ver proyección
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>

        {forecast.kind === "empty" ? (
          <p className="text-xs text-muted-foreground">
            Sin gastos fijos ni cuotas comprometidas para {nextMonthLabel}.
          </p>
        ) : forecast.kind === "unvalued" ? (
          <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs">
            <p className="font-semibold tabular-nums text-foreground">
              {forecast.nextArsCents > 0n && (
                <MaskedAmountSpan
                  value={formatMaskedCents(forecast.nextArsCents, "ARS", masked)}
                  masked={masked}
                />
              )}
              {forecast.nextArsCents > 0n && forecast.nextUsdCents > 0n && " + "}
              {forecast.nextUsdCents > 0n && (
                <MaskedAmountSpan
                  value={formatMaskedCents(forecast.nextUsdCents, "USD", masked)}
                  masked={masked}
                />
              )}
            </p>
            <p className="text-muted-foreground">
              Sin cotización USD disponible para comparar ARS y USD.
            </p>
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 sm:gap-4">
            <div className="min-w-0 space-y-0.5">
              <p className="text-[11px] text-muted-foreground">Comprometido (fijos + cuotas)</p>
              <p className="truncate text-sm font-semibold tabular-nums text-foreground sm:text-base">
                <MaskedAmountSpan
                  value={formatMaskedCents(forecast.nextCommittedCents, forecast.currency, masked)}
                  masked={masked}
                />
              </p>
              <p className="truncate text-xs tabular-nums text-muted-foreground">
                Fijos{" "}
                <MaskedAmountSpan
                  value={formatMaskedCents(forecast.nextFixedCents, forecast.currency, masked)}
                  masked={masked}
                />{" "}
                · Cuotas{" "}
                <MaskedAmountSpan
                  value={formatMaskedCents(
                    forecast.nextInstallmentsCents,
                    forecast.currency,
                    masked,
                  )}
                  masked={masked}
                />
              </p>
            </div>

            <div className="min-w-0 space-y-0.5 border-t border-border/70 pt-2 sm:border-t-0 sm:border-l sm:pt-0 sm:pl-4">
              <p className="text-[11px] text-muted-foreground">Variación vs. este mes</p>
              <p
                className={cn(
                  "truncate text-sm font-semibold tabular-nums sm:text-base",
                  forecast.deltaCents > 0n
                    ? "text-expense"
                    : forecast.deltaCents < 0n
                      ? "text-income"
                      : "text-foreground",
                )}
              >
                <MaskedAmountSpan
                  value={formatSignedMaskedDelta(forecast.deltaCents, forecast.currency, masked)}
                  masked={masked && forecast.deltaCents !== 0n}
                />
              </p>
              <p className="truncate text-xs tabular-nums text-muted-foreground">
                {forecast.deltaPctLabel !== null
                  ? `${forecast.deltaPctLabel} respecto a este mes`
                  : forecast.deltaCents === 0n
                    ? "Misma base comprometida"
                    : forecast.deltaCents > 0n
                      ? "Nuevos compromisos en el mes"
                      : "Se liberan todos los compromisos"}
              </p>
            </div>

            <div className="min-w-0 space-y-0.5 border-t border-border/70 pt-2 sm:border-t-0 sm:border-l sm:pt-0 sm:pl-4">
              <p className="text-[11px] text-muted-foreground">Presión vs. ingreso actual</p>
              <p
                title={
                  forecast.pressurePctLabel !== null && forecast.fixedRulePct !== null
                    ? `${forecast.pressurePctLabel} del ingreso actual (límite fijos ${forecast.fixedRulePct}%)`
                    : undefined
                }
                className={cn(
                  "truncate text-sm font-semibold tabular-nums sm:text-base",
                  PRESSURE_TONE_CLASS[forecast.pressureTone],
                )}
              >
                {forecast.pressurePctLabel !== null
                  ? `${forecast.pressurePctLabel} del ingreso`
                  : forecast.incomeStatus === "unvalued"
                    ? "Sin cotización"
                    : "Sin referencia"}
              </p>
              <p className="truncate text-xs tabular-nums text-muted-foreground">
                {forecast.marginCents === null ? (
                  forecast.incomeStatus === "unvalued"
                    ? "Falta TC USD para valuar ingresos"
                    : "Sin ingresos cargados este mes"
                ) : forecast.marginCents >= 0n ? (
                  <>
                    Holgura estimada{" "}
                    <MaskedAmountSpan
                      value={formatMaskedCents(forecast.marginCents, forecast.currency, masked)}
                      masked={masked}
                    />
                  </>
                ) : (
                  <>
                    Déficit base{" "}
                    <MaskedAmountSpan
                      value={formatMaskedCents(forecast.marginCents, forecast.currency, masked)}
                      masked={masked}
                    />
                  </>
                )}
              </p>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
