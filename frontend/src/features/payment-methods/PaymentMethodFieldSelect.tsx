import {
  formatPaymentMethodOptionLabel,
  selectSelectablePaymentMethods,
  type PaymentMethod,
} from "@/features/payment-methods/api";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";

interface PaymentMethodFieldSelectProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  paymentMethods: readonly PaymentMethod[];
  currentPaymentMethodId?: number | null;
  disabled?: boolean;
  isLoading?: boolean;
}

/** Optional payment-method `<Select>` shared across expense, fixed-expense, and installment forms. */
export function PaymentMethodFieldSelect({
  id,
  value,
  onChange,
  paymentMethods,
  currentPaymentMethodId,
  disabled = false,
  isLoading = false,
}: PaymentMethodFieldSelectProps) {
  const selectable = selectSelectablePaymentMethods(paymentMethods, currentPaymentMethodId);

  return (
    <div className="space-y-1.5">
      <Label htmlFor={id}>
        Medio de pago <span className="font-normal text-muted-foreground">(opcional)</span>
      </Label>
      <Select
        id={id}
        disabled={disabled || isLoading}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">
          {isLoading ? "Cargando medios…" : "Sin medio asignado"}
        </option>
        {selectable.map((method) => (
          <option key={method.id_medio_pago} value={method.id_medio_pago}>
            {formatPaymentMethodOptionLabel(method)}
          </option>
        ))}
      </Select>
    </div>
  );
}
