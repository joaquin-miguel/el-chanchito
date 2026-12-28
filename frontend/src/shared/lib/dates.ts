/**
 * Calendar date helpers anchored strictly to `America/Argentina/Buenos_Aires` (ART).
 *
 * Never use `new Date().toISOString().slice(0, 10)` (shifts to tomorrow after 21:00 ART)
 * or `new Date("YYYY-MM-DD")` (parses as UTC midnight and shifts to yesterday in ART).
 */

export const APP_TIMEZONE = "America/Argentina/Buenos_Aires";
export const MIN_MOVEMENT_YEAR = 1900;
export const MAX_MOVEMENT_YEAR = 2100;
export const MIN_MOVEMENT_DATE = `${MIN_MOVEMENT_YEAR}-01-01`;
export const MAX_MOVEMENT_DATE = `${MAX_MOVEMENT_YEAR}-12-31`;

const ISO_DATE_PATTERN = /^(\d{4})-(\d{2})-(\d{2})$/;
const MS_PER_DAY = 86_400_000;
const SOFT_WARNING_THRESHOLD_DAYS = 365;

const SPANISH_MONTHS: readonly string[] = [
  "Enero",
  "Febrero",
  "Marzo",
  "Abril",
  "Mayo",
  "Junio",
  "Julio",
  "Agosto",
  "Septiembre",
  "Octubre",
  "Noviembre",
  "Diciembre",
];

const SPANISH_SHORT_MONTHS: readonly string[] = [
  "ene",
  "feb",
  "mar",
  "abr",
  "may",
  "jun",
  "jul",
  "ago",
  "sep",
  "oct",
  "nov",
  "dic",
];

export interface YearMonth {
  year: number;
  month: number; // 1..12
}

const artIsoFormatter = new Intl.DateTimeFormat("en-CA", {
  timeZone: APP_TIMEZONE,
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

const artDateTimeFormatter = new Intl.DateTimeFormat("es-AR", {
  timeZone: APP_TIMEZONE,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

/** Return today's calendar date in Argentina time (`YYYY-MM-DD`). */
export function getTodayArtIsoDate(referenceDate: Date = new Date()): string {
  return artIsoFormatter.format(referenceDate);
}

/** Return the current calendar `{ year, month }` in Argentina time. */
export function getCurrentArtMonth(referenceDate: Date = new Date()): YearMonth {
  const parts = parseIsoDateParts(getTodayArtIsoDate(referenceDate));
  if (!parts) {
    throw new Error("Failed to resolve current ART calendar date.");
  }
  return { year: parts.year, month: parts.month };
}

/** Convert `{ year, month }` into a monotonic zero-based month index for calendar comparisons. */
export function toMonthIndex({ year, month }: YearMonth): number {
  return year * 12 + (month - 1);
}

/** Return the exact number of calendar days (`28..31`) in `{ year, month }` in UTC (leap-year safe). */
export function getDaysInMonth({ year, month }: YearMonth): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

/** Shift `{ year, month }` forward or backward while clamping to backend `1900..2100` bounds. */
export function shiftYearMonth(current: YearMonth, deltaMonths: number): YearMonth {
  const zeroBasedMonth = toMonthIndex(current) + deltaMonths;
  const minMonthIndex = MIN_MOVEMENT_YEAR * 12;
  const maxMonthIndex = MAX_MOVEMENT_YEAR * 12 + 11;
  const clamped = Math.min(maxMonthIndex, Math.max(minMonthIndex, zeroBasedMonth));
  const year = Math.floor(clamped / 12);
  const month = (clamped % 12) + 1;
  return { year, month };
}

export function isAtMinMovementMonth({ year, month }: YearMonth): boolean {
  return year <= MIN_MOVEMENT_YEAR && month <= 1;
}

export function isAtMaxMovementMonth({ year, month }: YearMonth): boolean {
  return year >= MAX_MOVEMENT_YEAR && month >= 12;
}

/** Validate that an ISO date string is a real calendar date within `1900-01-01..2100-12-31`. */
export function isIsoDateWithinMovementBounds(isoDate: string): boolean {
  const parts = parseIsoDateParts(isoDate);
  if (!parts || isoDateToUtcDayNumber(isoDate) === null) {
    return false;
  }
  return parts.year >= MIN_MOVEMENT_YEAR && parts.year <= MAX_MOVEMENT_YEAR;
}

/** Format `{ year, month }` for UI headings (e.g. `"Diciembre 2026"`). */
export function formatMonthLabel({ year, month }: YearMonth): string {
  const name = SPANISH_MONTHS[month - 1] ?? String(month);
  return `${name} ${year}`;
}

/** Return the 12 Spanish month names (index 0 = Enero .. 11 = Diciembre). */
export function getSpanishMonthNames(): readonly string[] {
  return SPANISH_MONTHS;
}

/** Parse `{ year, month }` from an ISO date string (`YYYY-MM-DD`). */
export function parseIsoYearMonth(isoDate: string): YearMonth | null {
  const parts = parseIsoDateParts(isoDate);
  if (!parts) {
    return null;
  }
  return { year: parts.year, month: parts.month };
}

/** Format an ISO month date (`YYYY-MM-01`) as `"Abril 2026"`. */
export function formatIsoMonthLabel(isoDate: string): string {
  const parsed = parseIsoYearMonth(isoDate);
  if (!parsed) {
    return isoDate;
  }
  return formatMonthLabel(parsed);
}

/** Format an ISO month date (`YYYY-MM-01`) compactly as `"abr 2026"`. */
export function formatShortIsoMonthLabel(isoDate: string): string {
  const parsed = parseIsoYearMonth(isoDate);
  if (!parsed) {
    return isoDate;
  }
  const shortName = SPANISH_SHORT_MONTHS[parsed.month - 1] ?? String(parsed.month);
  return `${shortName} ${parsed.year}`;
}

/** Return the ISO date string for a specific day inside `{ year, month }` (e.g. `"2026-11-05"`). */
export function formatYearMonthDayIso({ year, month }: YearMonth, day: number): string {
  const paddedYear = String(year).padStart(4, "0");
  const paddedMonth = String(month).padStart(2, "0");
  const paddedDay = String(day).padStart(2, "0");
  return `${paddedYear}-${paddedMonth}-${paddedDay}`;
}

/** Return the ISO first day of `{ year, month }` (e.g. `"2026-11-01"`). */
export function formatYearMonthStartIso(yearMonth: YearMonth): string {
  return formatYearMonthDayIso(yearMonth, 1);
}

/** Parse and validate the day of month (`1..31`) from a strict `YYYY-MM-DD` calendar date. */
export function parseIsoDayOfMonth(isoDate: string): number | null {
  if (isoDateToUtcDayNumber(isoDate) === null) {
    return null;
  }
  return parseIsoDateParts(isoDate)?.day ?? null;
}

/** Shift a valid ISO calendar date (`YYYY-MM-DD`) by `deltaDays` without local timezone drift. */
export function shiftIsoDateByDays(isoDate: string, deltaDays: number): string | null {
  if (!Number.isInteger(deltaDays) || isoDateToUtcDayNumber(isoDate) === null) {
    return null;
  }
  const parts = parseIsoDateParts(isoDate);
  if (!parts) {
    return null;
  }
  const utc = new Date(Date.UTC(parts.year, parts.month - 1, parts.day + deltaDays));
  const nextYear = String(utc.getUTCFullYear()).padStart(4, "0");
  const nextMonth = String(utc.getUTCMonth() + 1).padStart(2, "0");
  const nextDay = String(utc.getUTCDate()).padStart(2, "0");
  return `${nextYear}-${nextMonth}-${nextDay}`;
}

/** Format an ISO calendar date (`YYYY-MM-DD`) as `DD/MM/YYYY` without timezone conversion. */
export function formatDisplayDate(isoDate: string): string {
  const parts = parseIsoDateParts(isoDate);
  if (!parts) {
    return isoDate;
  }
  const day = String(parts.day).padStart(2, "0");
  const month = String(parts.month).padStart(2, "0");
  return `${day}/${month}/${parts.year}`;
}

/** Format an ISO-8601 timestamp (`actualizado_en`, `updated_at`) in Argentina time (ART). */
export function formatArtDateTime(isoTimestamp: string): string {
  const parsed = new Date(isoTimestamp);
  if (Number.isNaN(parsed.getTime())) {
    return isoTimestamp;
  }
  return artDateTimeFormatter.format(parsed);
}

/** Format an ISO calendar date (`YYYY-MM-DD`) compactly for mobile cards (e.g. `"11 dic"`). */
export function formatShortDisplayDate(isoDate: string): string {
  const parts = parseIsoDateParts(isoDate);
  if (!parts) {
    return isoDate;
  }
  const shortMonth = SPANISH_SHORT_MONTHS[parts.month - 1] ?? String(parts.month);
  return `${parts.day} ${shortMonth}`;
}

/**
 * Return `true` when `isoDate` is strictly more than 1 year (365 days) behind or ahead of today ART.
 * Used as a non-blocking UX hint while keeping the API open for historical entries (1900–2100).
 */
export function isDateFarFromToday(
  isoDate: string,
  todayIsoDate: string = getTodayArtIsoDate(),
): boolean {
  const targetDay = isoDateToUtcDayNumber(isoDate);
  const todayDay = isoDateToUtcDayNumber(todayIsoDate);
  if (targetDay === null || todayDay === null) {
    return false;
  }
  return Math.abs(targetDay - todayDay) > SOFT_WARNING_THRESHOLD_DAYS;
}

function parseIsoDateParts(
  isoDate: string,
): { year: number; month: number; day: number } | null {
  const match = ISO_DATE_PATTERN.exec(isoDate.trim());
  if (!match) {
    return null;
  }
  const year = Number(match[1]);
  const month = Number(match[2]);
  const day = Number(match[3]);
  if (month < 1 || month > 12 || day < 1 || day > 31) {
    return null;
  }
  return { year, month, day };
}

function isoDateToUtcDayNumber(isoDate: string): number | null {
  const parts = parseIsoDateParts(isoDate);
  if (!parts) {
    return null;
  }
  const timestamp = Date.UTC(parts.year, parts.month - 1, parts.day);
  // Reject invalid calendar dates like 2026-02-31 that Date.UTC silently overflows.
  const check = new Date(timestamp);
  if (
    check.getUTCFullYear() !== parts.year ||
    check.getUTCMonth() !== parts.month - 1 ||
    check.getUTCDate() !== parts.day
  ) {
    return null;
  }
  return Math.floor(timestamp / MS_PER_DAY);
}
