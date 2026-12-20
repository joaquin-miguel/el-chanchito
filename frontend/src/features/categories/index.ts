// Intentionally omits `CategoriesManagerCard` (used only inside lazy `SettingsPage`) so
// eager pages like `DashboardPage` do not pull the management UI into the initial chunk.
export {
  CATEGORY_NAME_MAX_LENGTH,
  formatCategoryOptionLabel,
  selectSelectableCategories,
  type Category,
  type CategoryCreate,
  type CategoryUpdate,
} from "@/features/categories/api";
export {
  categoryKeys,
  useCategoriesQuery,
  useCreateCategoryMutation,
  useUpdateCategoryMutation,
} from "@/features/categories/queries";
