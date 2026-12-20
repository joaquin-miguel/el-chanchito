import { apiClient } from "@/shared/api/client";
import { buildApiError } from "@/shared/api/errors";
import type { components } from "@/shared/api/schema";

export type Category = components["schemas"]["CategoryResponse"];
export type CategoryCreate = components["schemas"]["CategoryCreateRequest"];
export type CategoryUpdate = components["schemas"]["CategoryUpdateRequest"];

export const CATEGORY_NAME_MAX_LENGTH = 60;

/**
 * Return active categories for forms, plus an inactive `currentCategoryId` when editing
 * historical records so users can save edits without being forced to recategorize.
 */
export function selectSelectableCategories(
  categories: readonly Category[],
  currentCategoryId?: number | null,
): Category[] {
  return categories.filter(
    (category) => category.activa || (currentCategoryId != null && category.id_categoria === currentCategoryId),
  );
}

export function formatCategoryOptionLabel(category: Category): string {
  return category.activa ? category.nombre : `${category.nombre} (inactiva)`;
}

export async function fetchCategories(): Promise<Category[]> {
  const { data, error, response } = await apiClient.GET("/api/v1/categories");
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function createCategory(payload: CategoryCreate): Promise<Category> {
  const { data, error, response } = await apiClient.POST("/api/v1/categories", {
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}

export async function updateCategory(
  categoryId: number,
  payload: CategoryUpdate,
): Promise<Category> {
  const { data, error, response } = await apiClient.PATCH("/api/v1/categories/{category_id}", {
    params: { path: { category_id: categoryId } },
    body: payload,
  });
  if (error || !data) {
    throw buildApiError(error, response);
  }
  return data;
}
