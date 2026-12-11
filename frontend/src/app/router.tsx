import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppLayout } from "@/app/AppLayout";
import { PlaceholderPage } from "@/app/PlaceholderPage";
import { LoginPage, ProtectedRoute } from "@/features/auth";

export function AppRouter() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route
              index
              element={
                <PlaceholderPage
                  title="Inicio"
                  description="Resumen del mes y carga rápida de gastos variables (próximo ticket: T2.4)."
                  showSessionSummary
                />
              }
            />
            <Route
              path="movements"
              element={
                <PlaceholderPage
                  title="Movimientos"
                  description="Listado mensual, edición y borrado de ingresos y gastos (próximo ticket: T2.4)."
                />
              }
            />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
