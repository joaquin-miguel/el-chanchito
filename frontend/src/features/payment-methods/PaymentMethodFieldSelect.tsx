import {
  formatPaymentMethodOptionLabel,
  partitionPaymentMethodsByCredit,
  selectSelectablePaymentMethods,
  type PaymentMethod,
  type PaymentMethodPreferredGroup,
} from "@/features/payment-methods/api";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";

interface PaymentMethodFieldSelectProps {
  id: string;
  value: string;
  onChange: (value: string) => void;
  paymentMethods: readonly PaymentMethod[];
  currentPaymentMethodId?: number | null;
  preferredGroup?: PaymentMethodPreferredGroup;
  disabled?: boolean;
  isLoading?: boolean;
}

/** Optional payment-method `<Select>` grouping credit vs debit/cash according to form context. */
export function PaymentMethodFieldSelect({
  id,
  value,
  onChange,
  paymentMethods,
  currentPaymentMethodId,
  preferredGroup = "credit",
  disabled = false,
  isLoading = false,
}: PaymentMethodFieldSelectProps) {
  const selectable = selectSelectablePaymentMethods(paymentMethods, currentPaymentMethodId);
  const { credit, other } = partitionPaymentMethodsByCredit(selectable);
  const showGroups = credit.length > 0 && other.length > 0;
  const groups =
    preferredGroup === "non-credit"
      ? [
          { label: "Débito y efectivo", items: other },
          { label: "Tarjetas de crédito (1 pago)", items: credit },
        ]
      : [
          { label: "Tarjetas de crédito", items: credit },
          { label: "Débito y efectivo", items: other },
        ];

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
        {showGroups
          ? groups.map((group) => (
              <optgroup key={group.label} label={group.label}>
                {group.items.map((method) => (
                  <option key={method.id_medio_pago} value={method.id_medio_pago}>
                    {formatPaymentMethodOptionLabel(method)}
                  </option>
                ))}
              </optgroup>
            ))
          : selectable.map((method) => (
              <option key={method.id_medio_pago} value={method.id_medio_pago}>
                {formatPaymentMethodOptionLabel(method)}
              </option>
            ))}
      </Select>
    </div>
  );
}
