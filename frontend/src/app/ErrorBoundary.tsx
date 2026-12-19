import { Component, type ErrorInfo, type ReactNode } from "react";
import { AlertTriangle, RefreshCw } from "lucide-react";

import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { cn } from "@/shared/lib/utils";

interface ErrorBoundaryProps {
  children: ReactNode;
  /** Reset error state automatically when this key changes (e.g. `location.pathname`). */
  resetKey?: string;
  /** `"fullscreen"` for root crashes; `"inline"` inside `AppLayout` so navigation stays usable. */
  variant?: "fullscreen" | "inline";
}

interface ErrorBoundaryState {
  hasError: boolean;
  isChunkError: boolean;
}

const CHUNK_ERROR_PATTERNS = [
  "Failed to fetch dynamically imported module",
  "Importing a module script failed",
  "error loading dynamically imported module",
  "Unable to preload CSS",
] as const;

function isDynamicImportError(error: unknown): boolean {
  if (!(error instanceof Error)) {
    return false;
  }
  if (error.name === "ChunkLoadError") {
    return true;
  }
  return CHUNK_ERROR_PATTERNS.some((pattern) => error.message.includes(pattern));
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  state: ErrorBoundaryState = { hasError: false, isChunkError: false };

  static getDerivedStateFromError(error: unknown): ErrorBoundaryState {
    return {
      hasError: true,
      isChunkError: isDynamicImportError(error),
    };
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    // Log unexpected runtime errors (e.g. third-party chart or lazy-chunk failures) for debugging.
    console.error("Unhandled UI runtime error:", error, info.componentStack);
  }

  componentDidUpdate(prevProps: ErrorBoundaryProps): void {
    if (this.state.hasError && prevProps.resetKey !== this.props.resetKey) {
      this.setState({ hasError: false, isChunkError: false });
    }
  }

  private handleReset = (): void => {
    this.setState({ hasError: false, isChunkError: false });
  };

  render(): ReactNode {
    if (!this.state.hasError) {
      return this.props.children;
    }

    const { variant = "fullscreen" } = this.props;
    const { isChunkError } = this.state;

    return (
      <div
        className={cn(
          "flex items-center justify-center p-4",
          variant === "fullscreen" ? "min-h-dvh bg-background" : "py-12",
        )}
      >
        <Card className="w-full max-w-md">
          <CardHeader className="text-center">
            <div className="mx-auto mb-2 flex h-11 w-11 items-center justify-center rounded-full bg-destructive/10 text-destructive">
              <AlertTriangle className="h-5 w-5" aria-hidden="true" />
            </div>
            <CardTitle>
              {isChunkError ? "No se pudo cargar esta sección" : "Ocurrió un error inesperado"}
            </CardTitle>
            <CardDescription>
              {isChunkError
                ? "Puede haber un corte de conexión o una actualización reciente de la app. Recargá para volver a cargarla."
                : "Algo falló al renderizar esta vista. Tus datos están seguros en la base."}
            </CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-2 sm:flex-row sm:justify-center">
            {/* React.lazy caches rejected promises, so soft-resetting would loop on chunk errors. */}
            {!isChunkError && (
              <Button type="button" variant="outline" onClick={this.handleReset}>
                Reintentar vista
              </Button>
            )}
            <Button type="button" onClick={() => window.location.reload()}>
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              Recargar página
            </Button>
          </CardContent>
        </Card>
      </div>
    );
  }
}
