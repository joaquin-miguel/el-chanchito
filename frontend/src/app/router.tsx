import { lazy, Suspense, type ReactNode } from "react";
import { Loader2 } from "lucide-react";
import { BrowserRouter, Navigate, Route, Routes, useLocation } from "react-router-dom";

import { AppLayout } from "@/app/AppLayout";
import { LoginPage, ProtectedRoute } from "@/features/auth";
import { DashboardPage } from "@/features/dashboard";
import { getCardsTabPath } from "@/shared/lib/routes";

// Keep LoginPage and DashboardPage eager for fast PWA launch; lazy-load secondary routes on demand.
const AnalyticsPage = lazy(() =>
  import("@/features/analytics/AnalyticsPage").then((mod) => ({ default: mod.AnalyticsPage })),
);
const MovementsPage = lazy(() =>
  import("@/features/movements/MovementsPage").then((mod) => ({ default: mod.MovementsPage })),
);
const CardsAndFixedPage = lazy(() =>
  import("@/app/pages/CardsAndFixedPage").then((mod) => ({
    default: mod.CardsAndFixedPage,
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

/** Preserve bookmarks to `/fixed-expenses` and `/fixed-expenses?tab=installments` after unifying into `/cards`. */
function LegacyFixedExpensesRedirect() {
  const { search } = useLocation();
  const tab = new URLSearchParams(search).get("tab");
  const target =
    tab === "installments" ? getCardsTabPath("installments") : getCardsTabPath("fixed");
  return <Navigate to={target} replace />;
}

/** Redirect legacy `/settings?tab=payment-methods` links to `/cards` before mounting SettingsPage. */
function SettingsRoute() {
  const { search } = useLocation();
  if (new URLSearchParams(search).get("tab") === "payment-methods") {
    return <Navigate to={getCardsTabPath()} replace />;
  }
  return (
    <LazyRoute label="Cargando configuración…">
      <SettingsPage />
    </LazyRoute>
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
              path="cards"
              element={
                <LazyRoute label="Cargando tarjetas y fijos…">
                  <CardsAndFixedPage />
                </LazyRoute>
              }
            />
            <Route path="fixed-expenses" element={<LegacyFixedExpensesRedirect />} />
            <Route path="payment-methods" element={<Navigate to={getCardsTabPath()} replace />} />
            <Route
              path="trips"
              element={
                <LazyRoute label="Cargando viajes…">
                  <TripsPage />
                </LazyRoute>
              }
            />
            <Route path="settings" element={<SettingsRoute />} />
          </Route>
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}
