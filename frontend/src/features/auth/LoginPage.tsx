import { useState, type FormEvent } from "react";
import { useQuery } from "@tanstack/react-query";
import { AlertCircle, Info, Loader2, PiggyBank } from "lucide-react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { fetchDemoLoginHint } from "@/features/auth/api";
import { useAuth } from "@/features/auth/auth-context";
import { AuthLoadingScreen } from "@/features/auth/ProtectedRoute";
import { ApiError } from "@/shared/api/errors";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { Input } from "@/shared/components/ui/input";
import { Label } from "@/shared/components/ui/label";

const HTTP_UNAUTHORIZED = 401;
const HTTP_TOO_MANY_REQUESTS = 429;
const DEFAULT_REDIRECT_PATH = "/";

interface RedirectState {
  from?: {
    pathname?: string;
    search?: string;
  };
}

function resolveRedirectPath(state: unknown): string {
  const from = (state as RedirectState | null)?.from;
  const pathname = from?.pathname;
  if (!pathname || !pathname.startsWith("/") || pathname.startsWith("//") || pathname === "/login") {
    return DEFAULT_REDIRECT_PATH;
  }
  return `${pathname}${from?.search ?? ""}`;
}

function formatLoginError(error: unknown): string {
  if (error instanceof ApiError) {
    if (error.status === HTTP_UNAUTHORIZED) {
      return "Usuario o contraseña incorrectos.";
    }
    if (error.status === HTTP_TOO_MANY_REQUESTS) {
      if (error.retryAfterSeconds !== null) {
        return `Demasiados intentos fallidos. Esperá ${error.retryAfterSeconds} segundos e intentá nuevamente.`;
      }
      return "Demasiados intentos fallidos. Esperá un momento e intentá nuevamente.";
    }
    return error.detail;
  }

  return "No se pudo conectar con la API. Verificá que el servidor esté levantado.";
}

export function LoginPage() {
  const { status, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTarget = resolveRedirectPath(location.state);

  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isSubmitting, setIsSubmitting] = useState(false);

  const { data: demoHint } = useQuery({
    queryKey: ["auth", "demo-hint"],
    queryFn: fetchDemoLoginHint,
    enabled: status === "unauthenticated",
    staleTime: Number.POSITIVE_INFINITY,
    retry: 2,
  });

  const activeDemoCredentials =
    demoHint?.enabled && demoHint.username && demoHint.password
      ? { username: demoHint.username, password: demoHint.password }
      : null;

  if (status === "loading") {
    return <AuthLoadingScreen />;
  }

  if (status === "authenticated") {
    return <Navigate to={redirectTarget} replace />;
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>): Promise<void> {
    event.preventDefault();
    const trimmedUsername = username.trim();

    if (!trimmedUsername || !password) {
      setErrorMessage("Completá tu usuario y contraseña para ingresar.");
      return;
    }

    setErrorMessage(null);
    setIsSubmitting(true);

    try {
      await login({ username: trimmedUsername, password });
      navigate(redirectTarget, { replace: true });
    } catch (error) {
      setErrorMessage(formatLoginError(error));
    } finally {
      setIsSubmitting(false);
    }
  }

  return (
    <div className="flex min-h-dvh flex-col items-center justify-center bg-background px-4 pt-[max(2.5rem,env(safe-area-inset-top))] pb-[max(2.5rem,env(safe-area-inset-bottom))]">
      <div className="w-full max-w-sm space-y-6">
        <div className="flex flex-col items-center gap-2 text-center">
          <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-accent text-accent-foreground shadow-xs">
            <PiggyBank className="h-6 w-6" aria-hidden="true" />
          </div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">el-chanchito</h1>
          <p className="text-sm text-muted-foreground">Finanzas personales</p>
        </div>

        <Card>
          <CardHeader>
            <CardTitle>Iniciar sesión</CardTitle>
            <CardDescription>Ingresá con tu cuenta personal para acceder.</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleSubmit} className="space-y-4" noValidate>
              {errorMessage && (
                <div
                  role="alert"
                  className="flex items-start gap-2 rounded-md border border-destructive/30 bg-destructive/10 px-3 py-2.5 text-sm text-destructive"
                >
                  <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>{errorMessage}</span>
                </div>
              )}

              <div className="space-y-2">
                <Label htmlFor="username">Usuario</Label>
                <Input
                  id="username"
                  name="username"
                  type="text"
                  autoComplete="username"
                  autoCapitalize="none"
                  autoCorrect="off"
                  autoFocus
                  required
                  disabled={isSubmitting}
                  placeholder="tu_usuario"
                  value={username}
                  onChange={(event) => setUsername(event.target.value)}
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="password">Contraseña</Label>
                <Input
                  id="password"
                  name="password"
                  type="password"
                  autoComplete="current-password"
                  required
                  disabled={isSubmitting}
                  placeholder="••••••••"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                />
              </div>

              <Button type="submit" className="w-full" disabled={isSubmitting}>
                {isSubmitting ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    Ingresando…
                  </>
                ) : (
                  "Ingresar"
                )}
              </Button>
            </form>
          </CardContent>
        </Card>

        {activeDemoCredentials && (
          <div
            role="note"
            className="space-y-3 rounded-xl border border-accent-foreground/15 bg-accent/50 p-4 text-sm"
          >
            <div className="flex items-start gap-2.5">
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <div className="space-y-1">
                <p className="font-medium text-foreground">Acceso a la instancia Demo</p>
                <p className="text-xs text-muted-foreground">
                  Explorá la app con 8 meses de datos sintéticos usando estas credenciales públicas:
                </p>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-2 rounded-lg bg-background/80 px-3 py-2 text-xs">
              <div>
                <span className="text-muted-foreground">Usuario: </span>
                <code className="font-mono font-semibold text-foreground">
                  {activeDemoCredentials.username}
                </code>
              </div>
              <div>
                <span className="text-muted-foreground">Contraseña: </span>
                <code className="font-mono font-semibold text-foreground">
                  {activeDemoCredentials.password}
                </code>
              </div>
            </div>
            <Button
              type="button"
              variant="outline"
              size="sm"
              className="w-full"
              disabled={isSubmitting}
              onClick={() => {
                setUsername(activeDemoCredentials.username);
                setPassword(activeDemoCredentials.password);
                setErrorMessage(null);
              }}
            >
              Completar credenciales de demo
            </Button>
          </div>
        )}

        <p className="text-center text-xs text-muted-foreground">
          {activeDemoCredentials
            ? "Instancia de demostración con datos sintéticos"
            : "Instancia privada de uso personal"}
        </p>
      </div>
    </div>
  );
}
