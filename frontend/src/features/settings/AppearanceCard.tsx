import { Check, Monitor, Moon, Sun, type LucideIcon } from "lucide-react";

import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { useTheme, type ThemePreference } from "@/shared/context/theme-context";
import { cn } from "@/shared/lib/utils";

interface ThemeOption {
  value: ThemePreference;
  label: string;
  hint: string;
  icon: LucideIcon;
}

const THEME_OPTIONS: readonly ThemeOption[] = [
  {
    value: "system",
    label: "Sistema",
    hint: "Sigue el tema del dispositivo.",
    icon: Monitor,
  },
  {
    value: "light",
    label: "Claro",
    hint: "Fondo cálido claro.",
    icon: Sun,
  },
  {
    value: "dark",
    label: "Oscuro",
    hint: "Carbón cálido sutil.",
    icon: Moon,
  },
];

export function AppearanceCard() {
  const { preference, resolvedTheme, setPreference } = useTheme();

  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Apariencia</CardTitle>
        <CardDescription>
          Elegí el tema visual en este dispositivo.
          {preference === "system"
            ? ` Ahora en modo ${resolvedTheme === "dark" ? "oscuro" : "claro"} según tu sistema.`
            : ""}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div role="group" aria-label="Tema visual" className="grid gap-3 sm:grid-cols-3">
          {THEME_OPTIONS.map(({ value, label, hint, icon: Icon }) => {
            const selected = preference === value;
            return (
              <button
                key={value}
                type="button"
                aria-pressed={selected}
                onClick={() => setPreference(value)}
                className={cn(
                  "flex cursor-pointer flex-col items-start gap-1 rounded-lg border p-4 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-1 focus-visible:ring-offset-background",
                  selected
                    ? "border-primary bg-accent/50"
                    : "border-border hover:bg-secondary/60",
                )}
              >
                <div className="flex w-full items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-2 text-sm font-semibold">
                    <Icon className="h-4 w-4 text-muted-foreground" aria-hidden="true" />
                    {label}
                  </span>
                  {selected && (
                    <span className="inline-flex items-center gap-1 rounded-full bg-primary/15 px-2 py-0.5 text-xs font-medium text-primary">
                      <Check className="h-3 w-3" aria-hidden="true" /> Activo
                    </span>
                  )}
                </div>
                <span className="text-xs text-muted-foreground">{hint}</span>
              </button>
            );
          })}
        </div>
      </CardContent>
    </Card>
  );
}
