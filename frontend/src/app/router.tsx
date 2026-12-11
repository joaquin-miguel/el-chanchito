import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppLayout } from "@/app/AppLayout";
import { LoginPage, ProtectedRoute } from "@/features/auth";
import { DashboardPage } from "@/features/dashboard";
import { FixedExpensesPage } from "@/features/fixed-expenses";
import { InstallmentsPage } from "@/features/installments";
import { MovementsPage } from "@/features/movements";

export function AppRouter() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route index element={<DashboardPage />} />
            <Route path="movements" element={<MovementsPage />} />
            <Route path="fixed-expenses" element={<FixedExpensesPage />} />
            <Route path="installments" element={<InstallmentsPage />} />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
