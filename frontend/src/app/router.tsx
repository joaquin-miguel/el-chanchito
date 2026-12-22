import { lazy, Suspense, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { AppLayout } from "@/app/AppLayout";
import { LoginPage, ProtectedRoute } from "@/features/auth";
import { DashboardPage } from "@/features/dashboard";

// Keep LoginPage and DashboardPage eager for fast PWA launch; lazy-load secondary routes on demand.
const AnalyticsPage = lazy(() =>
  import("@/features/analytics/AnalyticsPage").then((mod) => ({ default: mod.AnalyticsPage })),
);
const MovementsPage = lazy(() =>
  import("@/features/movements/MovementsPage").then((mod) => ({ default: mod.MovementsPage })),
);
const FixedExpensesPage = lazy(() =>
  import("@/features/fixed-expenses/FixedExpensesPage").then((mod) => ({
    default: mod.FixedExpensesPage,
  })),
);
const PaymentMethodsPage = lazy(() =>
  import("@/features/payment-methods/PaymentMethodsPage").then((mod) => ({
    default: mod.PaymentMethodsPage,
  })),
);
const TripsPage = lazy(() =>
  import("@/features/trips/TripsPage").then((mod) => ({ default: mod.TripsPage })),
);
const SettingsPage = lazy(() =>
  import("@/features/settings/SettingsPage").then((mod) => ({ default: mod.SettingsPage })),
);

interface LazyRouteProps {
  label: string;
  children: ReactNode;
}

function RouteLoadingFallback({ label }: { label: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground"
    >
      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

function LazyRoute({ label, children }: LazyRouteProps) {
  return <Suspense fallback={<RouteLoadingFallback label={label} />}>{children}</Suspense>;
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
                <LazyRoute label="Cargando análisis…">
                  <AnalyticsPage />
                </LazyRoute>
              }
            />
            <Route
              path="movements"
              element={
                <LazyRoute label="Cargando movimientos…">
                  <MovementsPage />
                </LazyRoute>
              }
            />
            <Route
              path="fixed-expenses"
              element={
                <LazyRoute label="Cargando fijos y cuotas…">
                  <FixedExpensesPage />
                </LazyRoute>
              }
            />
            <Route
              path="payment-methods"
              element={
                <LazyRoute label="Cargando tarjetas…">
                  <PaymentMethodsPage />
                </LazyRoute>
              }
            />
            <Route
              path="trips"
              element={
                <LazyRoute label="Cargando viajes…">
                  <TripsPage />
                </LazyRoute>
              }
            />
            <Route
              path="settings"
              element={
                <LazyRoute label="Cargando configuración…">
                  <SettingsPage />
                </LazyRoute>
              }
            />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
