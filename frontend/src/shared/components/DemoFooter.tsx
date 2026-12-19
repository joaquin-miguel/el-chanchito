import { Button } from "@/shared/components/ui/button";
import {
  Dialog,
  DialogClose,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
  DialogTrigger,
} from "@/shared/components/ui/dialog";
import { cn } from "@/shared/lib/utils";

interface DemoFooterProps {
  className?: string;
}

/**
 * Discreet attribution and privacy footer rendered exclusively on the public Demo instance.
 */
export function DemoFooter({ className }: DemoFooterProps) {
  return (
    <footer
      aria-label="Información de la instancia demo"
      className={cn(
        "flex flex-wrap items-center justify-center gap-x-1.5 gap-y-1 text-center text-xs text-muted-foreground",
        className,
      )}
    >
      <span>© 2026 Joaquin Miguel</span>
      <span aria-hidden="true">·</span>
      <Dialog>
        <DialogTrigger asChild>
          <button
            type="button"
            className="inline-flex min-h-11 -my-3.5 cursor-pointer items-center px-1.5 underline decoration-border underline-offset-4 transition-colors hover:text-foreground hover:decoration-foreground focus-visible:rounded-xs focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Privacidad
          </button>
        </DialogTrigger>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Privacidad y uso de la Demo</DialogTitle>
            <DialogDescription>
              Instancia pública de demostración de el-chanchito.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3 text-sm leading-relaxed text-muted-foreground">
            <p>
              <strong className="font-medium text-foreground">Datos sintéticos:</strong> esta Demo
              usa datos financieros ficticios compartidos con cualquier visitante. No cargues
              información personal ni bancaria real.
            </p>
            <p>
              <strong className="font-medium text-foreground">Reinicio periódico:</strong> la base
              de demostración se restaura automáticamente de forma periódica.
            </p>
            <p>
              <strong className="font-medium text-foreground">Sin rastreo:</strong> solo se usa una
              cookie <code className="font-mono text-xs text-foreground">HttpOnly</code> técnica
              para mantener la sesión; no hay analíticas de terceros ni publicidad.
            </p>
            <p>
              <strong className="font-medium text-foreground">Uso libre:</strong> proyecto
              open-source sin fines comerciales, pensado para autohospedar tu propia instancia
              privada.
            </p>
          </div>
          <DialogFooter>
            <DialogClose asChild>
              <Button type="button" variant="outline" size="sm">
                Entendido
              </Button>
            </DialogClose>
          </DialogFooter>
        </DialogContent>
      </Dialog>
      <span aria-hidden="true">·</span>
      <span>Uso libre sin fines comerciales</span>
    </footer>
  );
}
