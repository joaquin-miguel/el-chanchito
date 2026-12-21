import { apiClient } from "@/shared/api/client";
import { buildApiError, getApiErrorMessage } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type Installment = components["schemas"]["InstallmentResponse"];
export type InstallmentDetail = components["schemas"]["InstallmentDetailResponse"];
export type InstallmentCreate = components["schemas"]["InstallmentCreateRequest"];
export type InstallmentUpdate = components["schemas"]["InstallmentUpdateRequest"];
export type InstallmentScheduleEntry = components["schemas"]["InstallmentScheduleEntryResponse"];
export type FutureCalendar = components["schemas"]["FutureCalendarResponse"];
export type FutureCalendarMonth = components["schemas"]["FutureCalendarMonthResponse"];

export type InstallmentCurrency = Installment["moneda"];
export type InstallmentStatus = Installment["status"];
export type FinancingMode = Installment["financing_mode"];

export const INSTALLMENT_STATUS_LABELS: Record<InstallmentStatus, string> = {
  active: "Activa",
  scheduled: "Programada",
  finished: "Finalizada",
};

export const FINANCING_MODE_LABELS: Record<FinancingMode, string> = {
  interest_free: "Sin interés",
  interest_rate: "Con interés",
  real_installment: "Cuota real",
};

export interface InstallmentsListParams {
  year: number;
  month: number;
  categoriaId?: number;
  medioPagoId?: number;
  sinMedioPago?: boolean;
  includeAll: boolean;
}

export interface InstallmentDetailParams {
  id: number;
  year: number;
  month: number;
}

export interface FutureCalendarParams {
  year: number;
  month: number;
  months: number;
  categoriaId?: number;
  medioPagoId?: number;
  sinMedioPago?: boolean;
}

export function getInstallmentErrorMessage(error: unknown, fallback: string): string {
  return getApiErrorMessage(error, fallback);
}

export async function fetchInstallments({
  year,
  month,
  categoriaId,
  medioPagoId,
  sinMedioPago,
  includeAll,
}: InstallmentsListParams): Promise<Installment[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/installments", {
    params: {
      query: {
        year,
        month,
        include_all: includeAll,
        ...(categoriaId !== undefined ? { categoria_id: categoriaId } : {}),
        ...(medioPagoId !== undefined ? { medio_pago_id: medioPagoId } : {}),
        ...(sinMedioPago ? { sin_medio_pago: true } : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchInstallmentDetail({
  id,
  year,
  month,
}: InstallmentDetailParams): Promise<InstallmentDetail> {
  const { data, error, response } = await apiClient.GET("/api/v1/installments/{id_cuota}", {
    params: {
      path: { id_cuota: id },
      query: { year, month },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function fetchFutureCalendar({
  year,
  month,
  months,
  categoriaId,
  medioPagoId,
  sinMedioPago,
}: FutureCalendarParams): Promise<FutureCalendar> {
  const { data, error, response } = await apiClient.GET("/api/v1/installments/calendar", {
    params: {
      query: {
        year,
        month,
        months,
        ...(categoriaId !== undefined ? { categoria_id: categoriaId } : {}),
        ...(medioPagoId !== undefined ? { medio_pago_id: medioPagoId } : {}),
        ...(sinMedioPago ? { sin_medio_pago: true } : {}),
      },
    },
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createInstallment(payload: InstallmentCreate): Promise<Installment> {
  const { data, error, response } = await apiClient.POST("/api/v1/installments", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateInstallment(
  installmentId: number,
  payload: InstallmentUpdate,
): Promise<Installment> {
  const { data, error, response } = await apiClient.PATCH("/api/v1/installments/{id_cuota}", {
    params: { path: { id_cuota: installmentId } },
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function deleteInstallment(installmentId: number): Promise<void> {
  const { error, response } = await apiClient.DELETE("/api/v1/installments/{id_cuota}", {
    params: { path: { id_cuota: installmentId } },
  });
  if (error) {
    throw buildApiError(error, response);
  }
}
