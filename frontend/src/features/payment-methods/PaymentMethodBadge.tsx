import { CreditCard } from "lucide-react";

interface PaymentMethodBadgeProps {
  paymentMethodId: number | null;
  labelById: ReadonlyMap<number, string>;
}

/** Subtle pill showing an expense's assigned payment method (renders nothing when unassigned). */
export function PaymentMethodBadge({ paymentMethodId, labelById }: PaymentMethodBadgeProps) {
  if (paymentMethodId === null) {
    return null;
  }
  const label = labelById.get(paymentMethodId) ?? `#${paymentMethodId}`;
  return (
    <span className="inline-flex items-center gap-1 rounded-md border border-border px-2 py-0.5 text-xs text-muted-foreground">
      <CreditCard className="h-3 w-3 shrink-0" aria-hidden="true" />
      {label}
    </span>
  );
}
