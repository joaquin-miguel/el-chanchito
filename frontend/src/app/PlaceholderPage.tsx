import { CheckCircle2 } from "lucide-react";

import { useAuth } from "@/features/auth";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";

interface PlaceholderPageProps {
  title: string;
  description: string;
  showSessionSummary?: boolean;
}

export function PlaceholderPage({
  title,
  description,
  showSessionSummary = false,
}: PlaceholderPageProps) {
  const { user } = useAuth();

  return (
    <section className="space-y-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight text-foreground">{title}</h1>
        <p className="text-sm text-muted-foreground">{description}</p>
      </div>

      {showSessionSummary && user && (
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2 text-primary">
              <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
              <CardTitle className="text-base">Sesión autenticada</CardTitle>
            </div>
            <CardDescription>
              Conectado contra FastAPI como{" "}
              <span className="font-medium text-foreground">{user.username}</span>.
            </CardDescription>
          </CardHeader>
          <CardContent className="text-sm text-muted-foreground">
            El Access JWT vive únicamente en memoria y la sesión se renueva automáticamente al
            recargar la página mediante la cookie HttpOnly de refresh.
          </CardContent>
        </Card>
      )}
    </section>
  );
}
