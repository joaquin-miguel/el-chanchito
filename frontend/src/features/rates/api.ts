import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type RateQuote = components["schemas"]["RateQuoteResponse"];
export type RatesOverview = components["schemas"]["RatesOverviewResponse"];
export type DollarRateType = RateQuote["tipo"];
export type RateSource = RateQuote["source"];

export const DOLLAR_RATE_LABELS: Record<DollarRateType, string> = {
  mep: "Dólar MEP",
  oficial: "Dólar Oficial",
};

export const RATE_SOURCE_LABELS: Record<RateSource, string> = {
  dolarapi: "En vivo (DolarAPI)",
  cache: "Caché (5 min)",
  db_fallback: "Último snapshot guardado",
};

export async function fetchRatesOverview(refresh = false): Promise<RatesOverview> {
  const { data, error, response } = await apiClient.GET("/api/v1/rates", {
    params: { query: { refresh } },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchCurrentRate(
  tipo?: DollarRateType,
  refresh = false,
): Promise<RateQuote> {
  const { data, error, response } = await apiClient.GET("/api/v1/rates/current", {
    params: {
      query: {
        refresh,
        ...(tipo !== undefined ? { tipo } : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
