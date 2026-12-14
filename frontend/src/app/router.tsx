import { lazy, Suspense } from "react";
import { Loader2 } from "lucide-react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppLayout } from "@/app/AppLayout";
import { LoginPage, ProtectedRoute } from "@/features/auth";
import { DashboardPage } from "@/features/dashboard";
import { FixedExpensesPage } from "@/features/fixed-expenses";
import { InstallmentsPage } from "@/features/installments";
import { InvestmentsPage } from "@/features/investments";
import { MovementsPage } from "@/features/movements";
import { SettingsPage } from "@/features/settings";
import { TripsPage } from "@/features/trips";

// Lazy-load AnalyticsPage so Recharts is split into its own chunk and never slows down `/` (PWA).
const AnalyticsPage = lazy(() =>
  import("@/features/analytics/AnalyticsPage").then((mod) => ({ default: mod.AnalyticsPage })),
);

function RouteLoadingFallback() {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      <span>Cargando análisis…</span>
    </div>
  );
}

export function AppRouter() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginPage />} />

        <Route element={<ProtectedRoute />}>
          <Route element={<AppLayout />}>
            <Route index element={<DashboardPage />} />
            <Route
              path="analytics"
              element={
                <Suspense fallback={<RouteLoadingFallback />}>
                  <AnalyticsPage />
                </Suspense>
              }
            />
            <Route path="movements" element={<MovementsPage />} />
            <Route path="fixed-expenses" element={<FixedExpensesPage />} />
            <Route path="installments" element={<InstallmentsPage />} />
            <Route path="investments" element={<InvestmentsPage />} />
            <Route path="trips" element={<TripsPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
