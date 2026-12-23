import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";
import { formatCentsWithPrefix, parseAmountToCents } from "@/shared/lib/money";

export type TripSummary = components["schemas"]["TripSummaryResponse"];
export type TripDetail = components["schemas"]["TripDetailResponse"];
export type TripItem = components["schemas"]["TripItemResponse"];
export type TripSavingsPlan = components["schemas"]["TripSavingsPlanResponse"];
export type TripCreate = components["schemas"]["TripCreateRequest"];
export type TripUpdate = components["schemas"]["TripUpdateRequest"];
export type TripItemCreate = components["schemas"]["TripItemCreateRequest"];
export type TripItemUpdate = components["schemas"]["TripItemUpdateRequest"];
export type TripCurrency = TripItem["moneda"];
export type TripItemStatus = TripItem["estado"];

export const TRIP_CURRENCIES: readonly TripCurrency[] = ["ARS", "USD", "EUR", "BRL", "CLP", "UYU"];
export const MANUAL_RATE_REQUIRED_CURRENCIES: ReadonlySet<TripCurrency> = new Set([
  "EUR",
  "BRL",
  "CLP",
  "UYU",
]);

export const TRIP_ITEM_STATUSES: readonly TripItemStatus[] = ["estimado", "reservado", "pagado"];
export const TRIP_STATUS_LABELS: Record<TripItemStatus, string> = {
  estimado: "Estimado",
  reservado: "Reservado",
  pagado: "Pagado",
};

export const TRIP_CATEGORY_SUGGESTIONS: readonly string[] = [
  "Vuelos",
  "Alojamiento",
  "Transporte",
  "Comida",
  "Actividades",
  "Compras",
  "Seguro",
  "Otros",
];

const CURRENCY_PREFIX: Record<TripCurrency, string> = {
  ARS: "$",
  USD: "US$",
  EUR: "€",
  BRL: "R$",
  CLP: "CLP",
  UYU: "UYU",
};

/** Format any of the 6 trip currencies using exact `bigint` cents (zero float). */
export function formatTripMoney(amount: string, currency: TripCurrency): string {
  return formatCentsWithPrefix(parseAmountToCents(amount), CURRENCY_PREFIX[currency]);
}

const tripKeys = {
  all: ["trips"] as const,
  list: () => [...tripKeys.all, "list"] as const,
  detail: (tripId: number) => [...tripKeys.all, "detail", tripId] as const,
};

function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error || result.data === undefined) {
    throw buildApiError(result.error, result.response);
  }
  return result.data;
}

function useTripMutation<TData, TVariables>(
  mutationFn: (variables: TVariables) => Promise<TData>,
  successMessage: string,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: tripKeys.all });
      toast.success(successMessage);
    },
  });
}

// `staleTime: 0` keeps live savings capacity and reference USD rate fresh on mount
// without coupling movements, rates, or settings mutations to the trips slice.
export function useTripsQuery() {
  return useQuery({
    queryKey: tripKeys.list(),
    queryFn: async () => unwrap(await apiClient.GET("/api/v1/trips")),
    staleTime: 0,
  });
}

export function useTripDetailQuery(tripId: number | null) {
  return useQuery({
    queryKey: tripId !== null ? tripKeys.detail(tripId) : [...tripKeys.all, "detail", "idle"],
    queryFn: async () => {
      if (tripId === null) throw new Error("Trip ID is required.");
      return unwrap(
        await apiClient.GET("/api/v1/trips/{id_viaje}", { params: { path: { id_viaje: tripId } } }),
      );
    },
    enabled: tripId !== null,
    staleTime: 0,
  });
}

export function useCreateTripMutation() {
  return useTripMutation(
    async (body: TripCreate) => unwrap(await apiClient.POST("/api/v1/trips", { body })),
    "Viaje creado",
  );
}

export function useUpdateTripMutation() {
  return useTripMutation(
    async ({ tripId, payload }: { tripId: number; payload: TripUpdate }) =>
      unwrap(
        await apiClient.PATCH("/api/v1/trips/{id_viaje}", {
          params: { path: { id_viaje: tripId } },
          body: payload,
        }),
      ),
    "Viaje actualizado",
  );
}

export function useDeleteTripMutation() {
  return useTripMutation(async (tripId: number) => {
    const { error, response } = await apiClient.DELETE("/api/v1/trips/{id_viaje}", {
      params: { path: { id_viaje: tripId } },
    });
    if (error) throw buildApiError(error, response);
  }, "Viaje eliminado");
}

export function useCreateTripItemMutation() {
  return useTripMutation(
    async ({ tripId, payload }: { tripId: number; payload: TripItemCreate }) =>
      unwrap(
        await apiClient.POST("/api/v1/trips/{id_viaje}/items", {
          params: { path: { id_viaje: tripId } },
          body: payload,
        }),
      ),
    "Ítem agregado al viaje",
  );
}

export function useUpdateTripItemMutation() {
  return useTripMutation(
    async ({ tripId, itemId, payload }: { tripId: number; itemId: number; payload: TripItemUpdate }) =>
      unwrap(
        await apiClient.PATCH("/api/v1/trips/{id_viaje}/items/{id_viaje_item}", {
          params: { path: { id_viaje: tripId, id_viaje_item: itemId } },
          body: payload,
        }),
      ),
    "Ítem actualizado",
  );
}

export function useDeleteTripItemMutation() {
  return useTripMutation(
    async ({ tripId, itemId }: { tripId: number; itemId: number }) => {
      const { error, response } = await apiClient.DELETE(
        "/api/v1/trips/{id_viaje}/items/{id_viaje_item}",
        { params: { path: { id_viaje: tripId, id_viaje_item: itemId } } },
      );
      if (error) throw buildApiError(error, response);
    },
    "Ítem eliminado",
  );
}
