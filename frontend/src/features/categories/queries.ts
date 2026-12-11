import { useQuery } from "@tanstack/react-query";

import { fetchCategories } from "@/features/categories/api";

const CATEGORIES_STALE_TIME_MS = 5 * 60_000;

export const categoryKeys = {
  all: ["categories"] as const,
};

export function useCategoriesQuery() {
  return useQuery({
    queryKey: categoryKeys.all,
    queryFn: fetchCategories,
    staleTime: CATEGORIES_STALE_TIME_MS,
  });
}
