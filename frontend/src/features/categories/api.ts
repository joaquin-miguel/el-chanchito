import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type Category = components["schemas"]["CategoryResponse"];

export async function fetchCategories(): Promise<Category[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/categories");
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
