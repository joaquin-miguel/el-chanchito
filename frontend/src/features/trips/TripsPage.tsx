import { useMemo, useState } from "react";
import {
  AlertCircle,
  Calendar,
  CheckCircle2,
  Clock,
  Loader2,
  MapPin,
  Pencil,
  PiggyBank,
  Plane,
  Plus,
  Trash2,
  Wallet,
} from "lucide-react";

import {
  formatTripMoney,
  TRIP_STATUS_LABELS,
  useDeleteTripItemMutation,
  useDeleteTripMutation,
  useTripDetailQuery,
  useTripsQuery,
  type TripItem,
  type TripItemStatus,
  type TripSavingsPlan,
  type TripSummary,
} from "@/features/trips/api";
import { TripFormDialog } from "@/features/trips/TripFormDialog";
import { TripItemFormDialog } from "@/features/trips/TripItemFormDialog";
import { getApiErrorMessage } from "@/shared/api/errors";
import { ConfirmDeleteDialog } from "@/shared/components/ConfirmDeleteDialog";
import { KpiCard } from "@/shared/components/KpiCard";
import { Button } from "@/shared/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/shared/components/ui/card";
import { Label } from "@/shared/components/ui/label";
import { Select } from "@/shared/components/ui/select";
import { useArtToday } from "@/shared/hooks/useArtToday";
import { formatDisplayDate } from "@/shared/lib/dates";
import {
  formatCents,
  formatMoney,
  formatPercentageDisplay,
  formatRate,
  parseAmountToCents,
} from "@/shared/lib/money";
import { cn } from "@/shared/lib/utils";

type DeleteTarget =
  | { kind: "trip"; trip: TripSummary }
  | { kind: "item"; item: TripItem };

const STATUS_BADGE: Record<TripItemStatus, string> = {
  pagado: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300",
  reservado: "bg-amber-500/15 text-amber-800 dark:text-amber-300",
  estimado: "bg-secondary text-muted-foreground",
};

const ALL_YEARS_FILTER = "all";

function getTripYear(trip: Pick<TripSummary, "fecha_inicio">): string {
  return trip.fecha_inicio.slice(0, 4);
}

function formatDateRange(start: string, end: string | null): string {
  return end ? `${formatDisplayDate(start)} – ${formatDisplayDate(end)}` : formatDisplayDate(start);
}

function formatRateProvenance(item: TripItem, rateLabel: string): string {
  if (item.fuente_tipo_cambio === "native_ars") return "ARS nativo";
  if (item.fuente_tipo_cambio === "manual" && item.tipo_cambio_aplicado) {
    return `Tasa manual ${formatRate(item.tipo_cambio_aplicado)}`;
  }
  if (item.fuente_tipo_cambio === "market_usd" && item.tipo_cambio_aplicado) {
    return `${rateLabel} ${formatRate(item.tipo_cambio_aplicado)}`;
  }
  return "Sin cotización";
}

function formatSavingsHint(plan: TripSavingsPlan): string {
  if (plan.items_sin_cotizacion > 0) return `${plan.items_sin_cotizacion} ítem(s) USD sin tasa`;
  if (plan.pendiente_ars !== null && parseAmountToCents(plan.pendiente_ars) === 0n) {
    const hasItems = plan.total_ars !== null && parseAmountToCents(plan.total_ars) > 0n;
    return hasItems ? "Viaje 100% pagado" : "Sin ítems cargados";
  }
  if (plan.capacidad_ahorro_mensual_ars === null) return "Capacidad mensual sin cotización USD";
  if (plan.es_alcanzable && plan.diferencia_mensual_ars !== null) {
    const pct =
      plan.porcentaje_capacidad_usada !== null
        ? `${formatPercentageDisplay(plan.porcentaje_capacidad_usada)} de tu ahorro`
        : "Alcanzable";
    const surplusCents = parseAmountToCents(plan.diferencia_mensual_ars);
    return surplusCents > 0n
      ? `${pct} · Sobran ${formatCents(surplusCents, "ARS")}/mes`
      : `${pct} · Justo con tu ahorro`;
  }
  if (plan.diferencia_mensual_ars !== null) {
    const deficitCents = -parseAmountToCents(plan.diferencia_mensual_ars);
    return `Faltan ${formatCents(deficitCents, "ARS")}/mes vs tu ahorro actual`;
  }
  return `Capacidad: ${formatMoney(plan.capacidad_ahorro_mensual_ars, "ARS")}/mes`;
}

function FeasibilityPill({ plan }: { plan: TripSavingsPlan }) {
  let label = "Falta capacidad";
  let tone = "bg-expense/15 text-expense";
  if (plan.es_alcanzable === null) {
    label = "Sin cotización";
    tone = "bg-secondary text-muted-foreground";
  } else if (plan.total_ars !== null && parseAmountToCents(plan.total_ars) === 0n) {
    label = "Sin ítems";
    tone = "bg-secondary text-muted-foreground";
  } else if (plan.pendiente_ars !== null && parseAmountToCents(plan.pendiente_ars) === 0n) {
    label = "Pagado";
    tone = "bg-emerald-500/15 text-emerald-700";
  } else if (plan.es_alcanzable) {
    label = "Alcanzable";
    tone = "bg-emerald-500/15 text-emerald-700";
  }
  return (
    <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-medium", tone)}>{label}</span>
  );
}

function LoadingCard({ label }: { label: string }) {
  return (
    <Card>
      <CardContent className="flex items-center gap-2 py-8 text-sm text-muted-foreground">
        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        {label}
      </CardContent>
    </Card>
  );
}

function ErrorAlert({ message }: { message: string }) {
  return (
    <p role="alert" className="flex items-center gap-2 text-sm text-destructive">
      <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
      {message}
    </p>
  );
}

export function TripsPage() {
  const { todayIsoDate } = useArtToday();
  const [yearFilter, setYearFilter] = useState<string>(ALL_YEARS_FILTER);
  const [selectedTripId, setSelectedTripId] = useState<number | null>(null);
  const [tripDialogOpen, setTripDialogOpen] = useState(false);
  const [editingTrip, setEditingTrip] = useState<TripSummary | null>(null);
  const [itemDialogOpen, setItemDialogOpen] = useState(false);
  const [editingItem, setEditingItem] = useState<TripItem | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null);

  const tripsQuery = useTripsQuery();
  const trips = useMemo(() => tripsQuery.data ?? [], [tripsQuery.data]);

  const yearOptions = useMemo(() => {
    const countsByYear = new Map<string, number>();
    for (const trip of trips) {
      const year = getTripYear(trip);
      countsByYear.set(year, (countsByYear.get(year) ?? 0) + 1);
    }
    return [...countsByYear.entries()]
      .sort(([yearA], [yearB]) => yearB.localeCompare(yearA))
      .map(([year, count]) => ({ year, count }));
  }, [trips]);

  // Fall back to "all" if the previously selected year no longer has trips (e.g. after deletion).
  const effectiveYearFilter =
    yearFilter !== ALL_YEARS_FILTER && yearOptions.some((option) => option.year === yearFilter)
      ? yearFilter
      : ALL_YEARS_FILTER;

  const filteredTrips = useMemo(
    () =>
      effectiveYearFilter === ALL_YEARS_FILTER
        ? trips
        : trips.filter((trip) => getTripYear(trip) === effectiveYearFilter),
    [trips, effectiveYearFilter],
  );

  const activeTripId =
    selectedTripId !== null && filteredTrips.some((t) => t.id_viaje === selectedTripId)
      ? selectedTripId
      : (filteredTrips[0]?.id_viaje ?? null);

  const detailQuery = useTripDetailQuery(activeTripId);
  const deleteTripMutation = useDeleteTripMutation();
  const deleteItemMutation = useDeleteTripItemMutation();

  const detail = detailQuery.data;
  const plan = detail?.plan;
  const rateLabel = detail?.dolar_referencia === "oficial" ? "Oficial" : "MEP";

  function openNewTripDialog(): void {
    setEditingTrip(null);
    setTripDialogOpen(true);
  }

  return (
    <section className="space-y-6">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">Viajes</h1>
          <p className="text-sm text-muted-foreground">
            Presupuestos multimoneda y plan de ahorro cruzado con tu capacidad mensual.
          </p>
        </div>
        <Button type="button" onClick={openNewTripDialog}>
          <Plus className="h-4 w-4" aria-hidden="true" />
          Nuevo viaje
        </Button>
      </header>

      {tripsQuery.isError && (
        <ErrorAlert message={getApiErrorMessage(tripsQuery.error, "No se pudieron cargar los viajes.")} />
      )}

      {tripsQuery.isLoading ? (
        <LoadingCard label="Cargando viajes…" />
      ) : trips.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center gap-3 py-12 text-center">
            <Plane className="h-9 w-9 text-muted-foreground/50" aria-hidden="true" />
            <div className="space-y-1">
              <p className="text-sm font-medium text-foreground">Todavía no tenés viajes armados</p>
              <p className="text-xs text-muted-foreground">
                Creá tu primer viaje para estimar costos en varias monedas y saber cuánto ahorrar
                por mes.
              </p>
            </div>
            <Button type="button" size="sm" onClick={openNewTripDialog}>
              <Plus className="h-4 w-4" aria-hidden="true" />
              Crear primer viaje
            </Button>
          </CardContent>
        </Card>
      ) : (
        <>
          <Card>
            <CardContent className="flex flex-col gap-3 p-4 sm:flex-row sm:items-end">
              <div className="space-y-1.5 sm:w-44">
                <Label htmlFor="trip-year-filter" className="text-xs text-muted-foreground">
                  Año
                </Label>
                <Select
                  id="trip-year-filter"
                  value={effectiveYearFilter}
                  onChange={(event) => setYearFilter(event.target.value)}
                >
                  <option value={ALL_YEARS_FILTER}>Todos los años ({trips.length})</option>
                  {yearOptions.map(({ year, count }) => (
                    <option key={year} value={year}>
                      {year} ({count})
                    </option>
                  ))}
                </Select>
              </div>

              <div className="flex-1 space-y-1.5">
                <Label htmlFor="trip-selector" className="text-xs text-muted-foreground">
                  Viaje ({filteredTrips.length})
                </Label>
                <Select
                  id="trip-selector"
                  value={activeTripId !== null ? String(activeTripId) : ""}
                  onChange={(event) => {
                    const nextId = Number.parseInt(event.target.value, 10);
                    if (Number.isFinite(nextId)) {
                      setSelectedTripId(nextId);
                    }
                  }}
                >
                  {filteredTrips.map((trip) => (
                    <option key={trip.id_viaje} value={trip.id_viaje}>
                      {trip.nombre} · {trip.destino} ({formatDisplayDate(trip.fecha_inicio)})
                    </option>
                  ))}
                </Select>
              </div>

              {effectiveYearFilter !== ALL_YEARS_FILTER && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="self-start sm:self-end"
                  onClick={() => setYearFilter(ALL_YEARS_FILTER)}
                >
                  Ver todos
                </Button>
              )}
            </CardContent>
          </Card>

          {detailQuery.isLoading ? (
            <LoadingCard label="Cargando detalle del viaje…" />
          ) : detailQuery.isError ? (
            <ErrorAlert
              message={getApiErrorMessage(detailQuery.error, "No se pudo cargar el detalle del viaje.")}
            />
          ) : detail && plan ? (
            <Card>
              <CardHeader className="flex flex-col gap-3 space-y-0 sm:flex-row sm:items-start sm:justify-between">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <CardTitle className="text-lg">{detail.nombre}</CardTitle>
                    <FeasibilityPill plan={plan} />
                  </div>
                  <CardDescription className="flex flex-wrap items-center gap-x-3 gap-y-1">
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="h-3.5 w-3.5" aria-hidden="true" /> {detail.destino}
                    </span>
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />{" "}
                      {formatDateRange(detail.fecha_inicio, detail.fecha_fin)}
                    </span>
                    {detail.cotizacion_usd && (
                      <span>
                        {rateLabel} {formatRate(detail.cotizacion_usd)}
                      </span>
                    )}
                  </CardDescription>
                  {detail.notas && (
                    <p className="pt-1 text-xs text-muted-foreground">{detail.notas}</p>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-1.5">
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => {
                      setEditingItem(null);
                      setItemDialogOpen(true);
                    }}
                  >
                    <Plus className="h-4 w-4" aria-hidden="true" />
                    Agregar ítem
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    className="h-9 w-9"
                    aria-label="Editar viaje"
                    onClick={() => {
                      setEditingTrip(detail);
                      setTripDialogOpen(true);
                    }}
                  >
                    <Pencil className="h-4 w-4" aria-hidden="true" />
                  </Button>
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    className="h-9 w-9 text-destructive hover:text-destructive"
                    aria-label="Eliminar viaje"
                    onClick={() => setDeleteTarget({ kind: "trip", trip: detail })}
                  >
                    <Trash2 className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </div>
              </CardHeader>

              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
                  <KpiCard
                    label="Total estimado"
                    value={plan.total_ars !== null ? formatMoney(plan.total_ars, "ARS") : "—"}
                    hint={
                      plan.reservado_ars !== null && plan.estimado_ars !== null
                        ? `Res. ${formatMoney(plan.reservado_ars, "ARS")} · Est. ${formatMoney(plan.estimado_ars, "ARS")}`
                        : "Falta cotización USD"
                    }
                    icon={Wallet}
                  />
                  <KpiCard
                    label="Pagado"
                    value={plan.pagado_ars !== null ? formatMoney(plan.pagado_ars, "ARS") : "—"}
                    hint={
                      plan.progreso_pct !== null
                        ? `${formatPercentageDisplay(plan.progreso_pct)} completado`
                        : "Sin valuación"
                    }
                    icon={CheckCircle2}
                    valueClassName="text-primary"
                  />
                  <KpiCard
                    label="Pendiente"
                    value={plan.pendiente_ars !== null ? formatMoney(plan.pendiente_ars, "ARS") : "—"}
                    hint={
                      plan.meses_restantes === 0
                        ? "Mes de salida alcanzado"
                        : plan.meses_restantes === 1
                          ? "Falta 1 mes para salir"
                          : `Faltan ${plan.meses_restantes} meses para salir`
                    }
                    icon={Clock}
                  />
                  <KpiCard
                    label="Ahorro mensual necesario"
                    value={
                      plan.ahorro_mensual_necesario_ars !== null
                        ? formatMoney(plan.ahorro_mensual_necesario_ars, "ARS")
                        : "—"
                    }
                    hint={formatSavingsHint(plan)}
                    icon={PiggyBank}
                    valueClassName={
                      plan.es_alcanzable === null
                        ? "text-muted-foreground"
                        : plan.es_alcanzable
                          ? "text-primary"
                          : "text-expense"
                    }
                  />
                </div>

                <div className="rounded-lg border border-border">
                  <div className="flex items-center justify-between border-b border-border bg-secondary/40 px-4 py-2.5">
                    <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                      Ítems del presupuesto ({detail.items.length})
                    </span>
                    {plan.capacidad_ahorro_mensual_ars !== null && (
                      <span className="text-xs tabular-nums text-muted-foreground">
                        Capacidad actual:{" "}
                        <strong className="text-foreground">
                          {formatMoney(plan.capacidad_ahorro_mensual_ars, "ARS")}/mes
                        </strong>
                      </span>
                    )}
                  </div>

                  {detail.items.length === 0 ? (
                    <div className="py-8 text-center text-sm text-muted-foreground">
                      Todavía no cargaste ítems en este viaje. Usá{" "}
                      <strong className="text-foreground">Agregar ítem</strong> para empezar.
                    </div>
                  ) : (
                    <ul className="divide-y divide-border">
                      {detail.items.map((item) => (
                        <li
                          key={item.id_viaje_item}
                          className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
                        >
                          <div className="min-w-0 space-y-1">
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className={cn(
                                  "rounded-full px-2 py-0.5 text-[11px] font-medium",
                                  STATUS_BADGE[item.estado],
                                )}
                              >
                                {TRIP_STATUS_LABELS[item.estado]}
                              </span>
                              <span className="rounded-md bg-secondary px-2 py-0.5 text-xs font-medium text-secondary-foreground">
                                {item.categoria}
                              </span>
                              <span className="truncate text-sm font-medium text-foreground">
                                {item.concepto}
                              </span>
                            </div>
                            <p className="text-xs tabular-nums text-muted-foreground">
                              {formatTripMoney(item.monto, item.moneda)} ·{" "}
                              {formatRateProvenance(item, rateLabel)}
                            </p>
                          </div>

                          <div className="flex items-center justify-between gap-3 sm:justify-end">
                            <span className="text-sm font-semibold tabular-nums text-foreground">
                              {item.monto_ars !== null
                                ? formatMoney(item.monto_ars, "ARS")
                                : "Sin cotización"}
                            </span>
                            <div className="flex items-center gap-1">
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8"
                                aria-label="Editar ítem"
                                onClick={() => {
                                  setEditingItem(item);
                                  setItemDialogOpen(true);
                                }}
                              >
                                <Pencil className="h-4 w-4" aria-hidden="true" />
                              </Button>
                              <Button
                                type="button"
                                variant="ghost"
                                size="icon"
                                className="h-8 w-8 text-destructive hover:text-destructive"
                                aria-label="Eliminar ítem"
                                onClick={() => setDeleteTarget({ kind: "item", item })}
                              >
                                <Trash2 className="h-4 w-4" aria-hidden="true" />
                              </Button>
                            </div>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>
              </CardContent>
            </Card>
          ) : null}
        </>
      )}

      <TripFormDialog
        open={tripDialogOpen}
        onOpenChange={setTripDialogOpen}
        trip={editingTrip}
        defaultDate={todayIsoDate}
        onSaved={(saved) => {
          const savedYear = getTripYear(saved);
          if (effectiveYearFilter !== ALL_YEARS_FILTER && savedYear !== effectiveYearFilter) {
            setYearFilter(savedYear);
          }
          setSelectedTripId(saved.id_viaje);
        }}
      />

      {detail && (
        <TripItemFormDialog
          open={itemDialogOpen}
          onOpenChange={setItemDialogOpen}
          tripId={detail.id_viaje}
          item={editingItem}
          referenceDollarLabel={rateLabel}
        />
      )}

      <ConfirmDeleteDialog
        open={deleteTarget !== null}
        onOpenChange={(open) => !open && setDeleteTarget(null)}
        title={deleteTarget?.kind === "trip" ? "Eliminar viaje" : "Eliminar ítem"}
        description={
          deleteTarget?.kind === "trip"
            ? `¿Eliminar "${deleteTarget.trip.nombre}" (${deleteTarget.trip.destino}) y todos sus ítems?`
            : deleteTarget?.kind === "item"
              ? `¿Eliminar "${deleteTarget.item.concepto}" (${formatTripMoney(deleteTarget.item.monto, deleteTarget.item.moneda)})?`
              : ""
        }
        onConfirm={async () => {
          if (!deleteTarget) return;
          if (deleteTarget.kind === "trip") {
            const deletedId = deleteTarget.trip.id_viaje;
            await deleteTripMutation.mutateAsync(deletedId);
            if (selectedTripId === deletedId) setSelectedTripId(null);
            if (
              effectiveYearFilter !== ALL_YEARS_FILTER &&
              filteredTrips.every((trip) => trip.id_viaje === deletedId)
            ) {
              setYearFilter(ALL_YEARS_FILTER);
            }
          } else {
            await deleteItemMutation.mutateAsync({
              tripId: deleteTarget.item.viaje_id,
              itemId: deleteTarget.item.id_viaje_item,
            });
          }
        }}
      />
    </section>
  );
}
