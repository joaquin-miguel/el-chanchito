import { useState } from "react";
import {
  ArrowLeftRight,
  BarChart3,
  CreditCard,
  Landmark,
  LayoutDashboard,
  LogOut,
  PiggyBank,
  Plane,
  Repeat,
  Settings,
  type LucideIcon,
} from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";

import { useAuth } from "@/features/auth";
import { Button } from "@/shared/components/ui/button";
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
  { to: "/analytics", label: "Análisis", icon: BarChart3, showInMobileBottom: false },
  { to: "/movements", label: "Movimientos", mobileLabel: "Movs.", icon: ArrowLeftRight, showInMobileBottom: true },
  { to: "/fixed-expenses", label: "Gastos fijos", mobileLabel: "Fijos", icon: Repeat, showInMobileBottom: true },
  { to: "/installments", label: "Cuotas", icon: CreditCard, showInMobileBottom: true },
  { to: "/investments", label: "Inversiones", mobileLabel: "Invers.", icon: Landmark, showInMobileBottom: true },
  { to: "/trips", label: "Viajes", icon: Plane, showInMobileBottom: false },
  { to: "/settings", label: "Configuración", icon: Settings, showInMobileBottom: false },
];

const MOBILE_BOTTOM_NAV_ITEMS = NAV_ITEMS.filter((item) => item.showInMobileBottom);

export function AppLayout() {
  const { user, logout } = useAuth();
  const [isLoggingOut, setIsLoggingOut] = useState(false);

  async function handleLogout(): Promise<void> {
    setIsLoggingOut(true);
    try {
      await logout();
    } finally {
      setIsLoggingOut(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col bg-background md:flex-row">
      {/* Desktop sidebar */}
      <aside className="hidden md:flex md:w-60 md:shrink-0 md:flex-col md:border-r md:border-border md:bg-card">
        <div className="flex h-16 items-center gap-2.5 border-b border-border px-5">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-accent text-primary">
            <PiggyBank className="h-5 w-5" aria-hidden="true" />
          </div>
          <span className="text-base font-semibold tracking-tight text-foreground">
            el-chanchito
          </span>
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
      <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-border bg-card/95 px-4 backdrop-blur md:hidden">
        <div className="flex items-center gap-2">
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-accent text-primary">
            <PiggyBank className="h-4 w-4" aria-hidden="true" />
          </div>
          <span className="text-sm font-semibold tracking-tight text-foreground">
            el-chanchito
          </span>
        </div>

        <div className="flex items-center gap-1">
          <span className="hidden max-w-24 truncate text-xs text-muted-foreground sm:inline">
            {user?.username ?? ""}
          </span>
          <NavLink
            to="/analytics"
            aria-label="Análisis"
            className={({ isActive }) =>
              cn(
                "inline-flex h-9 w-9 items-center justify-center rounded-md transition-colors",
                isActive
                  ? "bg-accent text-primary"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground",
              )
            }
          >
            <BarChart3 className="h-4 w-4" aria-hidden="true" />
          </NavLink>
          <NavLink
            to="/trips"
            aria-label="Viajes"
            className={({ isActive }) =>
              cn(
                "inline-flex h-9 w-9 items-center justify-center rounded-md transition-colors",
                isActive
                  ? "bg-accent text-primary"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground",
              )
            }
          >
            <Plane className="h-4 w-4" aria-hidden="true" />
          </NavLink>
          <NavLink
            to="/settings"
            aria-label="Configuración"
            className={({ isActive }) =>
              cn(
                "inline-flex h-9 w-9 items-center justify-center rounded-md transition-colors",
                isActive
                  ? "bg-accent text-primary"
                  : "text-muted-foreground hover:bg-secondary hover:text-foreground",
              )
            }
          >
            <Settings className="h-4 w-4" aria-hidden="true" />
          </NavLink>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            aria-label="Cerrar sesión"
            disabled={isLoggingOut}
            onClick={() => void handleLogout()}
          >
            <LogOut className="h-4 w-4" aria-hidden="true" />
            <span className="hidden sm:inline">Salir</span>
          </Button>
        </div>
      </header>

      {/* Main page content */}
      <main className="flex-1 px-4 py-6 pb-24 md:px-8 md:py-8 md:pb-8">
        <div className="mx-auto w-full max-w-5xl">
          <Outlet />
        </div>
      </main>

      {/* Mobile bottom navigation */}
      <nav
        aria-label="Navegación móvil"
        className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-card/95 backdrop-blur md:hidden"
      >
        <div className="grid grid-cols-5 pb-[env(safe-area-inset-bottom)]">
          {MOBILE_BOTTOM_NAV_ITEMS.map(({ to, label, mobileLabel, icon: Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                cn(
                  "flex min-h-16 flex-col items-center justify-center gap-1 text-[11px] transition-colors",
                  isActive ? "font-medium text-primary" : "text-muted-foreground",
                )
              }
            >
              <Icon className="h-5 w-5" aria-hidden="true" />
              <span>{mobileLabel ?? label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
    </div>
  );
}
