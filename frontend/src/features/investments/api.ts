import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type Investment = components["schemas"]["InvestmentResponse"];
export type InvestmentCreate = components["schemas"]["InvestmentCreateRequest"];
export type InvestmentUpdate = components["schemas"]["InvestmentUpdateRequest"];
export type InvestmentType = Investment["tipo"];

export const INVESTMENT_TYPE_LABELS: Record<InvestmentType, string> = {
  compra_usd: "Compra USD",
  venta_usd: "Venta USD",
  otro: "Otro",
};

export interface InvestmentsListParams {
  year?: number;
  month?: number;
  includeAll: boolean;
}

export async function fetchInvestments({
  year,
  month,
  includeAll,
}: InvestmentsListParams): Promise<Investment[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/investments", {
    params: {
      query: {
        include_all: includeAll,
        ...(!includeAll && year !== undefined && month !== undefined ? { year, month } : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createInvestment(payload: InvestmentCreate): Promise<Investment> {
  const { data, error, response } = await apiClient.POST("/api/v1/investments", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateInvestment(
  id: number,
  payload: InvestmentUpdate,
): Promise<Investment> {
  const { data, error, response } = await apiClient.PATCH("/api/v1/investments/{id_inversion}", {
    params: { path: { id_inversion: id } },
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteInvestment(id: number): Promise<void> {
  const { error, response } = await apiClient.DELETE("/api/v1/investments/{id_inversion}", {
    params: { path: { id_inversion: id } },
  });
  if (error) {
    throw buildApiError(error, response);
  }
}
