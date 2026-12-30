import { useEffect, useState } from "react";
import {
  ArrowLeftRight,
  BarChart3,
  CreditCard,
  LayoutDashboard,
  LogOut,
  Plane,
  Plus,
  Settings,
  type LucideIcon,
} from "lucide-react";
import { NavLink, Outlet, useLocation, useSearchParams } from "react-router-dom";

import { ErrorBoundary } from "@/app/ErrorBoundary";
import { useAuth, useDemoHint } from "@/features/auth";
import { QuickMovementDialog } from "@/features/movements/QuickMovementDialog";
import { DemoFooter } from "@/shared/components/DemoFooter";
import { Button } from "@/shared/components/ui/button";
import { SelectedMonthProvider } from "@/shared/context/SelectedMonthProvider";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { cn } from "@/shared/lib/utils";

interface NavItem {
  to: string;
  label: string;
  mobileLabel?: string;
  icon: LucideIcon;
  end?: boolean;
  showInMobileBottom?: boolean;
}

const NAV_ITEMS: readonly NavItem[] = [
  { to: "/", label: "Inicio", icon: LayoutDashboard, end: true, showInMobileBottom: true },
  { to: "/movements", label: "Movimientos", mobileLabel: "Movs.", icon: ArrowLeftRight, showInMobileBottom: true },
  { to: "/cards", label: "Tarjetas y fijos", mobileLabel: "Tarjetas", icon: CreditCard, showInMobileBottom: true },
  { to: "/analytics", label: "Análisis", icon: BarChart3, showInMobileBottom: true },
  { to: "/trips", label: "Viajes", icon: Plane, showInMobileBottom: false },
  { to: "/settings", label: "Configuración", icon: Settings, showInMobileBottom: false },
];

const MOBILE_BOTTOM_NAV_ITEMS = NAV_ITEMS.filter((item) => item.showInMobileBottom);
const MOBILE_LEFT_NAV_ITEMS = MOBILE_BOTTOM_NAV_ITEMS.slice(0, 2);
const MOBILE_RIGHT_NAV_ITEMS = MOBILE_BOTTOM_NAV_ITEMS.slice(2);

function MobileBottomNavLink({ to, label, mobileLabel, icon: Icon, end }: NavItem) {
  return (
    <NavLink
      to={to}
      end={end}
      aria-label={mobileLabel ? label : undefined}
      className={({ isActive }) =>
        cn(
          "flex min-h-16 flex-col items-center justify-center gap-1 text-[11px] transition-colors active:bg-secondary/60",
          isActive ? "font-medium text-primary" : "text-muted-foreground",
        )
      }
    >
      <Icon className="h-5 w-5" aria-hidden="true" />
      <span>{mobileLabel ?? label}</span>
    </NavLink>
  );
}

export function AppLayout() {
  const { pathname, key: locationKey } = useLocation();
  const [searchParams, setSearchParams] = useSearchParams();
  const { todayIsoDate } = useArtToday();
  const { user, logout } = useAuth();
  const { data: demoHint } = useDemoHint();
  const [isLoggingOut, setIsLoggingOut] = useState(false);
  // Scope manual modal state to `location.key` so browser Back/Forward never reopens it.
  const [quickModalLocationKey, setQuickModalLocationKey] = useState<string | null>(null);
  const isDemoInstance = demoHint?.enabled === true;

  // Support PWA home-screen shortcut `/?quick=1` from any route without effect-driven state updates.
  const isQuickShortcutActive = searchParams.get("quick") === "1";
  const isQuickModalOpen = quickModalLocationKey === locationKey || isQuickShortcutActive;

  // Reset viewport scroll on route transitions (ignores `?tab=` changes within the same pathname).
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [pathname]);

  function handleQuickDialogOpenChange(open: boolean): void {
    setQuickModalLocationKey(open ? locationKey : null);
    if (!open && isQuickShortcutActive) {
      const nextParams = new URLSearchParams(searchParams);
      nextParams.delete("quick");
      setSearchParams(nextParams, { replace: true });
    }
  }

  async function handleLogout(): Promise<void> {
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
    }
  }

  return (
    <SelectedMonthProvider>
      <div className="flex min-h-dvh flex-col bg-background md:flex-row">
        {/* Desktop sidebar */}
        <aside className="hidden md:flex md:w-60 md:shrink-0 md:flex-col md:border-r md:border-border md:bg-card">
          <div className="flex h-16 items-center gap-2.5 border-b border-border px-5">
            <img
              src="/favicon.png"
              alt=""
              aria-hidden="true"
              className="h-9 w-9 shrink-0 object-contain"
            />
            <span className="font-display text-base font-semibold tracking-tight text-foreground">
              el-chanchito
            </span>
          </div>

          <div className="px-3 pt-3">
            <Button
              type="button"
              className="w-full"
              onClick={() => handleQuickDialogOpenChange(true)}
            >
              <Plus className="h-4 w-4" aria-hidden="true" />
              Carga rápida
            </Button>
          </div>

          <nav aria-label="Navegación principal" className="flex-1 space-y-1 p-3">
            {NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
              <NavLink
                key={to}
                to={to}
                end={end}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors",
                    isActive
                      ? "bg-accent font-medium text-accent-foreground"
                      : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                  )
                }
              >
                <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
                <span>{label}</span>
              </NavLink>
            ))}
          </nav>

          <div className="border-t border-border p-4">
            <div className="mb-3 truncate px-1">
              <p className="text-xs text-muted-foreground">Sesión activa</p>
              <p className="truncate text-sm font-medium text-foreground">
                {user?.username ?? "—"}
              </p>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="w-full justify-start"
              disabled={isLoggingOut}
              onClick={() => void handleLogout()}
            >
              <LogOut className="h-4 w-4" aria-hidden="true" />
              {isLoggingOut ? "Cerrando…" : "Cerrar sesión"}
            </Button>
          </div>
        </aside>

        {/* Mobile top bar */}
        <header className="sticky top-0 z-20 border-b border-border bg-card/95 pt-[env(safe-area-inset-top)] backdrop-blur md:hidden">
          <div className="flex h-14 items-center justify-between pr-[max(1rem,env(safe-area-inset-right))] pl-[max(1rem,env(safe-area-inset-left))]">
            <div className="flex items-center gap-2">
              <img
                src="/favicon.png"
                alt=""
                aria-hidden="true"
                className="h-8 w-8 shrink-0 object-contain"
              />
              <span className="font-display text-sm font-semibold tracking-tight text-foreground">
                el-chanchito
              </span>
            </div>

            <div className="flex items-center gap-1">
              <span className="hidden max-w-24 truncate text-xs text-muted-foreground sm:inline">
                {user?.username ?? ""}
              </span>
              <NavLink
                to="/settings"
                aria-label="Configuración"
                className={({ isActive }) =>
                  cn(
                    "inline-flex h-11 w-11 items-center justify-center rounded-md transition-colors",
                    isActive
                      ? "bg-accent text-accent-foreground"
                      : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                  )
                }
              >
                <Settings className="h-5 w-5" aria-hidden="true" />
              </NavLink>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label="Cerrar sesión"
                className="sm:w-auto sm:px-3"
                disabled={isLoggingOut}
                onClick={() => void handleLogout()}
              >
                <LogOut className="h-5 w-5" aria-hidden="true" />
                <span className="hidden sm:inline">Salir</span>
              </Button>
            </div>
          </div>
        </header>

        {/* Main page content */}
        <main className="flex flex-1 flex-col py-6 pr-[max(1rem,env(safe-area-inset-right))] pb-[calc(5rem+env(safe-area-inset-bottom))] pl-[max(1rem,env(safe-area-inset-left))] md:px-8 md:py-8 md:pb-8">
          <div className="mx-auto flex w-full max-w-5xl flex-1 flex-col">
            <div className="flex-1">
              <ErrorBoundary variant="inline" resetKey={pathname}>
                <Outlet />
              </ErrorBoundary>
            </div>
            {isDemoInstance && <DemoFooter className="mt-10 border-t border-border/70 pt-4" />}
          </div>
        </main>

        {/* Mobile bottom navigation with centered Quick Entry button */}
        <nav
          aria-label="Navegación móvil"
          className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-card/95 pr-[env(safe-area-inset-right)] pb-[env(safe-area-inset-bottom)] pl-[env(safe-area-inset-left)] backdrop-blur md:hidden"
        >
          <div className="grid grid-cols-5 items-center">
            {MOBILE_LEFT_NAV_ITEMS.map((item) => (
              <MobileBottomNavLink key={item.to} {...item} />
            ))}

            <div className="flex items-center justify-center">
              <button
                type="button"
                aria-label="Carga rápida"
                onClick={() => handleQuickDialogOpenChange(true)}
                className="flex h-11 w-11 cursor-pointer items-center justify-center rounded-full bg-primary text-primary-foreground shadow-sm transition-transform hover:bg-primary/90 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background"
              >
                <Plus className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            {MOBILE_RIGHT_NAV_ITEMS.map((item) => (
              <MobileBottomNavLink key={item.to} {...item} />
            ))}
          </div>
        </nav>

        <QuickMovementDialog
          open={isQuickModalOpen}
          onOpenChange={handleQuickDialogOpenChange}
          defaultDate={todayIsoDate}
        />
      </div>
    </SelectedMonthProvider>
  );
}
