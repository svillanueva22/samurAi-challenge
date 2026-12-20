import { useState } from "react";

import { useItems } from "../../api/items";
import { useStock } from "../../api/stock";
import type { Listing } from "../../api/types";
import { plural } from "../../lib/format";
import { EmptyState } from "../../ui/EmptyState";
import { ErrorState } from "../../ui/ErrorState";
import { FilterGroup } from "../../ui/FilterGroup";
import { LoadingState } from "../../ui/LoadingState";
import { PageHeader } from "../../ui/PageHeader";
import { NoSkuCallout } from "./NoSkuCallout";
import { StockTable } from "./StockTable";

type View = "all" | "out" | "in";

const VIEWS: { value: View; label: string }[] = [
  { value: "all", label: "Todos" },
  { value: "out", label: "Sin stock" },
  { value: "in", label: "Con stock" },
];

export function StockPage() {
  const stock = useStock();
  const items = useItems();
  const [view, setView] = useState<View>("all");

  if (stock.data === undefined) {
    if (stock.isError) {
      return (
        <>
          <PageHeader title="Stock" />
          <ErrorState
            error={stock.error}
            message="No pudimos traer el stock."
            onRetry={() => void stock.refetch()}
          />
        </>
      );
    }
    return (
      <>
        <PageHeader title="Stock" />
        <LoadingState label="Cargando el stock" />
      </>
    );
  }

  const entries = stock.data.items;
  const outCount = entries.filter((e) => e.stock === 0).length;
  const counts: Record<View, number> = {
    all: entries.length,
    out: outCount,
    in: entries.length - outCount,
  };
  const visible = entries.filter(
    (e) => view === "all" || (view === "out" ? e.stock === 0 : e.stock > 0),
  );
  const noSku = (items.data?.items ?? []).filter((p) =>
    p.variations.some((v) => v.sku === null),
  );

  return (
    <>
      <PageHeader
        title={
          outCount > 0
            ? `Te quedaste sin stock de ${outCount} SKU`
            : "Tenés stock de todo"
        }
        description={pausedSummary(entries.flatMap((e) => e.listings))}
      />
      <FilterGroup
        label="Filtrar SKU"
        options={VIEWS.map((v) => ({
          value: v.value,
          label: (
            <>
              {v.label}{" "}
              <span style={{ fontWeight: 400 }}>{counts[v.value]}</span>
            </>
          ),
        }))}
        value={view}
        onChange={setView}
      />
      {visible.length === 0 ? (
        <EmptyState title="No hay SKU para mostrar" />
      ) : (
        <StockTable entries={visible} />
      )}
      {noSku.length > 0 && <NoSkuCallout publications={noSku} />}
    </>
  );
}

/** Counts each paused publication or variation once, even if several SKUs list it. */
function pausedSummary(listings: Listing[]): string | undefined {
  const paused = new Map<string, Listing>();
  for (const l of listings) {
    if (l.status === "paused")
      paused.set(`${l.publication_id}:${l.variation_id}`, l);
  }
  const variations = [...paused.values()].filter(
    (l) => l.variation_id !== null,
  ).length;
  const publications = paused.size - variations;
  if (paused.size === 0) return undefined;
  const parts = [
    publications > 0
      ? plural(publications, "publicación", "publicaciones")
      : null,
    variations > 0 ? plural(variations, "variación", "variaciones") : null,
  ].filter((p) => p !== null);
  return `Pausamos ${parts.join(" y ")}. Se reactivan solas si vuelve el stock.`;
}
