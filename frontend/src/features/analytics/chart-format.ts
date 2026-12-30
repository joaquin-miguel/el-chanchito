import {
  formatCents,
  formatCompactMoneyTick,
  parseAmountToCents,
  REFERENCE_DOLLAR_LABELS,
} from "@/shared/lib/money";

export { formatCompactMoneyTick as formatCompactAxisTick, REFERENCE_DOLLAR_LABELS };

export const EVOLUTION_HORIZON_OPTIONS = [
  { value: 6, label: "6m" },
  { value: 12, label: "12m" },
] as const;

/** Format integer tenths of a percent (`245n -> "24,5%"`, `200n -> "20%"`) with zero float math. */
export function formatTenthsPercent(tenths: bigint, showPlus = false): string {
  const isNegative = tenths < 0n;
  const abs = isNegative ? -tenths : tenths;
  const whole = abs / 10n;
  const frac = abs % 10n;
  const sign = isNegative ? "-" : showPlus && tenths > 0n ? "+" : "";
  return frac === 0n ? `${sign}${whole}%` : `${sign}${whole},${frac}%`;
}

const RATE_SCALE = 10_000n;
const UNSIGNED_DECIMAL_PATTERN = /^\d+(?:\.\d+)?$/;

/** Parse a positive `NUMERIC(12, 4)` rate string into exact ten-thousandths (`bigint`). */
function parseRateScaled(rate: string | null): bigint | null {
  if (!rate) {
    return null;
  }
  const trimmed = rate.trim();
  if (!UNSIGNED_DECIMAL_PATTERN.test(trimmed)) {
    return null;
  }
  const [integerPart = "0", fractionPart = ""] = trimmed.split(".");
  const scaled = BigInt(integerPart) * RATE_SCALE + BigInt(fractionPart.slice(0, 4).padEnd(4, "0"));
  return scaled > 0n ? scaled : null;
}

/** Return the absolute value of a `bigint` without floating-point conversion. */
export function absBigInt(value: bigint): bigint {
  return value < 0n ? -value : value;
}

/** Round `numerator / denominator` half-away-from-zero strictly in `bigint`. */
export function divRoundHalfUp(numerator: bigint, denominator: bigint): bigint {
  const isNegative = numerator < 0n;
  const absNum = isNegative ? -numerator : numerator;
  const rounded = (absNum + denominator / 2n) / denominator;
  return isNegative ? -rounded : rounded;
}

/** Combine native ARS + USD into exact 2-decimal ARS cents using a 4-decimal FX rate. */
export function toConsolidatedArsCents(
  amountArs: string,
  amountUsd: string,
  rate: string | null,
): bigint {
  const arsCents = parseAmountToCents(amountArs);
  const usdCents = parseAmountToCents(amountUsd);
  const rateScaled = parseRateScaled(rate);
  if (usdCents === 0n || rateScaled === null) {
    return arsCents;
  }
  return arsCents + divRoundHalfUp(usdCents * rateScaled, RATE_SCALE);
}

/** Convert exact ARS cents into exact USD cents using a 4-decimal FX rate (`null` if no rate). */
export function convertArsCentsToUsdCents(arsCents: bigint, rate: string | null): bigint | null {
  const rateScaled = parseRateScaled(rate);
  return rateScaled !== null ? divRoundHalfUp(arsCents * RATE_SCALE, rateScaled) : null;
}

/** Convert an ARS amount string into exact USD cents using a 4-decimal FX rate (`null` if no rate). */
export function convertArsToUsdCents(amountArs: string | null, rate: string | null): bigint | null {
  return amountArs !== null ? convertArsCentsToUsdCents(parseAmountToCents(amountArs), rate) : null;
}

/** Format an ARS amount string converted to USD (`null` when rate is missing). */
export function formatArsAsUsd(amountArs: string | null, rate: string | null): string | null {
  const usdCents = convertArsToUsdCents(amountArs, rate);
  return usdCents !== null ? formatCents(usdCents, "USD") : null;
}

/** Convert exact `bigint` cents to `number` strictly for Recharts SVG pixel coordinates. */
export function centsToChartNumber(cents: bigint | null): number | null {
  return cents === null ? null : Number(cents) / 100;
}

/** Convert an exact API decimal string to `number` strictly for Recharts SVG pixel coordinates. */
export function toChartNumber(amount: string | null): number | null {
  if (amount === null) {
    return null;
  }
  const parsed = Number(amount);
  return Number.isFinite(parsed) ? parsed : null;
}

/** Resolve Recharts v3 `activeTooltipIndex` into a non-negative integer array index. */
export function resolveChartClickIndex(index: number | string | null | undefined): number | null {
  if (typeof index === "number") {
    return Number.isInteger(index) && index >= 0 ? index : null;
  }
  if (typeof index === "string" && /^\d+$/.test(index)) {
    return Number(index);
  }
  return null;
}
