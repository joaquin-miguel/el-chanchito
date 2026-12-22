/**
 * Exact decimal money parsing, summation, and Argentine display formatting.
 *
 * Avoids IEEE-754 floating-point math completely by working with decimal strings
 * and integer cents (`bigint`) matching PostgreSQL `NUMERIC(14, 2)`.
 */

export type CurrencyCode = "ARS" | "USD";

const MAX_INTEGER_DIGITS = 12;
const DECIMAL_SCALE = 2;
const CANONICAL_DECIMAL_PATTERN = /^\d{1,12}(?:\.\d{1,2})?$/;
const SIGNED_DECIMAL_PATTERN = /^-?\d+(?:\.\d+)?$/;
const CURRENCY_PREFIX: Record<CurrencyCode, string> = {
  ARS: "$",
  USD: "US$",
};

export type MoneyParseResult =
  | { ok: true; value: string }
  | { ok: false; error: string };

/**
 * Validate and normalize user-entered money input into a canonical decimal string
 * accepted by FastAPI (`"12500.50"`), accepting either `,` or `.` as the decimal separator.
 */
export function parseMoneyInput(raw: string): MoneyParseResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: false, error: "Ingresá un monto." };
  }

  if (trimmed.startsWith("-")) {
    return { ok: false, error: "El monto debe ser mayor a cero." };
  }

  const normalized = trimmed.replace(",", ".");
  // Reject multiple separators explicitly so thousands separators like "12.500" are never misread.
  if (!CANONICAL_DECIMAL_PATTERN.test(normalized)) {
    return {
      ok: false,
      error: "Ingresá un monto válido con hasta 2 decimales (sin separador de miles, ej. 12500,50).",
    };
  }

  const [integerPartRaw, fractionPart = ""] = normalized.split(".");
  const integerPart = integerPartRaw.replace(/^0+(?=\d)/, "");
  if (integerPart.length > MAX_INTEGER_DIGITS) {
    return { ok: false, error: "El monto supera el máximo permitido." };
  }

  const canonical = fractionPart.length > 0 ? `${integerPart}.${fractionPart}` : integerPart;
  if (parseAmountToCents(canonical) <= 0n) {
    return { ok: false, error: "El monto debe ser mayor a cero." };
  }

  return { ok: true, value: canonical };
}

/** Parse a canonical decimal string from the API (e.g. `"12500.50"`) into exact integer cents. */
export function parseAmountToCents(amount: string): bigint {
  const trimmed = amount.trim();
  if (!SIGNED_DECIMAL_PATTERN.test(trimmed)) {
    return 0n;
  }

  const isNegative = trimmed.startsWith("-");
  const unsigned = isNegative ? trimmed.slice(1) : trimmed;
  const [integerPart = "0", fractionPart = ""] = unsigned.split(".");
  const paddedFraction = fractionPart.slice(0, DECIMAL_SCALE).padEnd(DECIMAL_SCALE, "0");
  const cents = BigInt(integerPart) * 100n + BigInt(paddedFraction);

  return isNegative ? -cents : cents;
}

/** Sum an array of canonical decimal strings with zero floating-point drift. */
export function sumAmountsInCents(amounts: readonly string[]): bigint {
  let total = 0n;
  for (const amount of amounts) {
    total += parseAmountToCents(amount);
  }
  return total;
}

export interface CurrencyTotals {
  arsCents: bigint;
  usdCents: bigint;
  hasArs: boolean;
  hasUsd: boolean;
}

/** Group and sum monetary entries into exact integer cents separated by `ARS` and `USD`. */
export function sumByCurrency<T>(
  items: readonly T[],
  getEntry: (item: T) => { amount: string; currency: CurrencyCode } | null,
): CurrencyTotals {
  let arsCents = 0n;
  let usdCents = 0n;
  let hasArs = false;
  let hasUsd = false;

  for (const item of items) {
    const entry = getEntry(item);
    if (!entry) {
      continue;
    }
    const cents = parseAmountToCents(entry.amount);
    if (entry.currency === "USD") {
      usdCents += cents;
      hasUsd = true;
    } else {
      arsCents += cents;
      hasArs = true;
    }
  }

  return { arsCents, usdCents, hasArs, hasUsd };
}

/** Format integer cents with an arbitrary currency symbol/code prefix (zero float). */
export function formatCentsWithPrefix(cents: bigint, prefix: string): string {
  const isNegative = cents < 0n;
  const absolute = isNegative ? -cents : cents;
  const integerPart = (absolute / 100n).toString();
  const fractionPart = (absolute % 100n).toString().padStart(DECIMAL_SCALE, "0");
  const groupedInteger = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const sign = isNegative ? "-" : "";

  return `${sign}${prefix} ${groupedInteger},${fractionPart}`;
}

/** Format integer cents into Argentine display notation (e.g. `"$ 12.500,50"` or `"US$ 100,00"`). */
export function formatCents(cents: bigint, currency: CurrencyCode = "ARS"): string {
  return formatCentsWithPrefix(cents, CURRENCY_PREFIX[currency]);
}

/** Format an API decimal string directly for display. */
export function formatMoney(amount: string, currency: CurrencyCode = "ARS"): string {
  return formatCents(parseAmountToCents(amount), currency);
}

/** Prepare an API decimal string for pre-filling an edit input (strips trailing `.00`). */
export function formatMoneyForInput(amount: string): string {
  const trimmed = amount.trim();
  return trimmed.endsWith(".00") ? trimmed.slice(0, -3) : trimmed;
}

const RATE_DECIMAL_PATTERN = /^\d{1,3}(?:\.\d{1,4})?$/;

/**
 * Validate and normalize a non-negative percentage input (`0` to `999.9999`, max 4 decimals)
 * into a canonical decimal string accepted by FastAPI (`"15.5"`).
 */
export function parsePercentageInput(raw: string): MoneyParseResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: false, error: "Ingresá una tasa de interés (o 0 si es sin interés)." };
  }

  if (trimmed.startsWith("-")) {
    return { ok: false, error: "La tasa de interés no puede ser negativa." };
  }

  const normalized = trimmed.replace(",", ".");
  if (!RATE_DECIMAL_PATTERN.test(normalized)) {
    return {
      ok: false,
      error: "Ingresá una tasa válida entre 0 y 999,9999 (hasta 4 decimales).",
    };
  }

  const [integerPartRaw, fractionPart = ""] = normalized.split(".");
  const integerPart = integerPartRaw.replace(/^0+(?=\d)/, "");
  const canonical = fractionPart.length > 0 ? `${integerPart}.${fractionPart}` : integerPart;
  return { ok: true, value: canonical };
}

/** Format an API percentage string (e.g. `"15.5000"`) for display/input (`"15,5%"` or `"15.5"`). */
export function formatPercentageForInput(rate: string): string {
  const trimmed = rate.trim();
  if (!trimmed.includes(".")) {
    return trimmed;
  }
  const stripped = trimmed.replace(/\.?0+$/, "");
  return stripped || "0";
}

export function formatPercentageDisplay(rate: string): string {
  return `${formatPercentageForInput(rate).replace(".", ",")}%`;
}

const EXCHANGE_RATE_DECIMAL_PATTERN = /^\d{1,8}(?:\.\d{1,4})?$/;
const UNSIGNED_DECIMAL_PATTERN = /^\d+(?:\.\d+)?$/;

/**
 * Validate and normalize a strictly positive `NUMERIC(12, 4)` exchange rate input
 * (`0.0001` to `99999999.9999`) accepting `,` or `.` as decimal separator.
 */
export function parseRateInput(raw: string): MoneyParseResult {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: false, error: "Ingresá una cotización." };
  }

  if (trimmed.startsWith("-")) {
    return { ok: false, error: "La cotización debe ser mayor a cero." };
  }

  const normalized = trimmed.replace(",", ".");
  if (!EXCHANGE_RATE_DECIMAL_PATTERN.test(normalized)) {
    return {
      ok: false,
      error: "Ingresá una cotización válida con hasta 4 decimales (sin separador de miles).",
    };
  }

  const [integerPartRaw, fractionPart = ""] = normalized.split(".");
  const integerPart = integerPartRaw.replace(/^0+(?=\d)/, "");
  const paddedFraction = fractionPart.padEnd(4, "0");
  const scaled = BigInt(integerPart) * 10_000n + BigInt(paddedFraction);
  if (scaled <= 0n) {
    return { ok: false, error: "La cotización debe ser mayor a cero." };
  }

  const canonical = fractionPart.length > 0 ? `${integerPart}.${fractionPart}` : integerPart;
  return { ok: true, value: canonical };
}

/** Format an API exchange rate string (`"1195.2500"`) for Argentine display (`"$ 1.195,25"`). */
export function formatRate(rate: string): string {
  const trimmed = rate.trim();
  if (!UNSIGNED_DECIMAL_PATTERN.test(trimmed)) {
    return trimmed;
  }

  const [integerPartRaw, fractionRaw = ""] = trimmed.split(".");
  const integerPart = integerPartRaw.replace(/^0+(?=\d)/, "") || "0";
  const groupedInteger = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const trimmedFraction = fractionRaw.slice(0, 4).replace(/0+$/, "");
  const displayFraction =
    trimmedFraction.length < 2 ? trimmedFraction.padEnd(2, "0") : trimmedFraction;

  return `$ ${groupedInteger},${displayFraction}`;
}

/** Prepare an API exchange rate string for pre-filling an edit input (strips trailing zeros). */
export function formatRateForInput(rate: string): string {
  return formatPercentageForInput(rate);
}

export const REFERENCE_DOLLAR_LABELS: Record<"mep" | "oficial", string> = {
  mep: "MEP",
  oficial: "Oficial",
};

const FX_RATE_SCALE = 10_000n;

/** Round `numerator / denominator` half-away-from-zero strictly in `bigint`. */
function divRoundHalfUpBigInt(numerator: bigint, denominator: bigint): bigint {
  const isNegative = numerator < 0n;
  const absNum = isNegative ? -numerator : numerator;
  const rounded = (absNum + denominator / 2n) / denominator;
  return isNegative ? -rounded : rounded;
}

/**
 * Convert exact USD cents into exact ARS cents using a 4-decimal FX rate (`NUMERIC(12, 4)`).
 * Returns `0n` when `usdCents === 0n` (even without a rate) and `null` when non-zero USD lacks a valid rate.
 */
export function convertUsdCentsToArsCents(usdCents: bigint, rate: string | null): bigint | null {
  if (usdCents === 0n) {
    return 0n;
  }
  const trimmed = rate?.trim() ?? "";
  if (!UNSIGNED_DECIMAL_PATTERN.test(trimmed)) {
    return null;
  }
  const [integerPart = "0", fractionPart = ""] = trimmed.split(".");
  const rateScaled =
    BigInt(integerPart) * FX_RATE_SCALE + BigInt(fractionPart.slice(0, 4).padEnd(4, "0"));
  if (rateScaled <= 0n) {
    return null;
  }
  return divRoundHalfUpBigInt(usdCents * rateScaled, FX_RATE_SCALE);
}

/** Compact Argentine axis tick formatter (`$1,2M`, `$450k`, `US$1,5k`). */
export function formatCompactMoneyTick(value: number, currency: CurrencyCode = "ARS"): string {
  const prefix = CURRENCY_PREFIX[currency];
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);

  if (abs >= 1_000_000) {
    const formatted = (abs / 1_000_000).toFixed(1).replace(/\.0$/, "").replace(".", ",");
    return `${sign}${prefix}${formatted}M`;
  }
  if (abs >= 1_000) {
    const formatted = (abs / 1_000)
      .toFixed(abs >= 100_000 ? 0 : 1)
      .replace(/\.0$/, "")
      .replace(".", ",");
    return `${sign}${prefix}${formatted}k`;
  }
  return `${sign}${prefix}${Math.round(abs)}`;
}
