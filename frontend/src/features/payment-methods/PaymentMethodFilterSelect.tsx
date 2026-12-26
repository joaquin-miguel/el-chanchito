import {
  formatPaymentMethodOptionLabel,
  partitionPaymentMethodsByCredit,
  UNASSIGNED_PAYMENT_METHOD_FILTER,
  type PaymentMethod,
} from "@/features/payment-methods/api";
import { Select } from "@/shared/components/ui/select";
import { cn } from "@/shared/lib/utils";

interface PaymentMethodFilterSelectProps {
  value: string;
  onChange: (value: string) => void;
  paymentMethods: readonly PaymentMethod[];
  className?: string;
}

/** Filter `<Select>` supporting all methods, unassigned (`sin_medio_pago=true`), or one ID. */
export function PaymentMethodFilterSelect({
  value,
  onChange,
  paymentMethods,
  className,
}: PaymentMethodFilterSelectProps) {
  const { credit, other } = partitionPaymentMethodsByCredit(paymentMethods);
  const showGroups = credit.length > 0 && other.length > 0;

  return (
    <Select
      aria-label="Filtrar por medio de pago"
      value={value}
      onChange={(event) => onChange(event.target.value)}
      className={cn("sm:w-52", className)}
    >
      <option value="">Todos los medios</option>
      <option value={UNASSIGNED_PAYMENT_METHOD_FILTER}>Sin medio asignado</option>
      {showGroups ? (
        <>
          <optgroup label="Tarjetas de crédito">
            {credit.map((method) => (
              <option key={method.id_medio_pago} value={method.id_medio_pago}>
                {formatPaymentMethodOptionLabel(method)}
              </option>
            ))}
          </optgroup>
          <optgroup label="Débito y efectivo">
            {other.map((method) => (
              <option key={method.id_medio_pago} value={method.id_medio_pago}>
                {formatPaymentMethodOptionLabel(method)}
              </option>
            ))}
          </optgroup>
        </>
      ) : (
        paymentMethods.map((method) => (
          <option key={method.id_medio_pago} value={method.id_medio_pago}>
            {formatPaymentMethodOptionLabel(method)}
          </option>
        ))
      )}
    </Select>
  );
}
