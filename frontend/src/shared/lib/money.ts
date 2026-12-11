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

/** Format integer cents into Argentine display notation (e.g. `"$ 12.500,50"` or `"US$ 100,00"`). */
export function formatCents(cents: bigint, currency: CurrencyCode = "ARS"): string {
  const isNegative = cents < 0n;
  const absolute = isNegative ? -cents : cents;
  const integerPart = (absolute / 100n).toString();
  const fractionPart = (absolute % 100n).toString().padStart(DECIMAL_SCALE, "0");
  const groupedInteger = integerPart.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const sign = isNegative ? "-" : "";

  return `${sign}${CURRENCY_PREFIX[currency]} ${groupedInteger},${fractionPart}`;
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
