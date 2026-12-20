import type { PublicationStatus, StockEntry } from "../../api/types";
import type { Tone } from "../../ui/StatusPill";
import { StatusPill } from "../../ui/StatusPill";

const STATUS: Record<PublicationStatus, { label: string; tone: Tone }> = {
  active: { label: "Activa", tone: "success" },
  paused: { label: "Pausada", tone: "warning" },
  closed: { label: "Cerrada", tone: "neutral" },
  under_review: { label: "En revisión", tone: "neutral" },
  inactive: { label: "Inactiva", tone: "neutral" },
};

/** The service already sends SKUs sorted by stock, so rows keep the order they arrive in. */
export function StockTable({ entries }: { entries: StockEntry[] }) {
  return (
    <section className="sa-window" aria-label="Stock por SKU">
      <div className="scroll">
        <table className="t">
          <thead>
            <tr>
              <th scope="col" style={{ width: "26%" }}>
                SKU
              </th>
              <th scope="col" style={{ width: "14%" }}>
                Quedan
              </th>
              <th scope="col" style={{ width: "60%" }}>
                Dónde se vende
              </th>
            </tr>
          </thead>
          <tbody>
            {entries.map((entry) => (
              <tr key={entry.sku}>
                <th scope="row">
                  {entry.sku}
                  {entry.listings.length > 0 && (
                    <small style={{ fontWeight: 400 }}>
                      {describe(entry.listings[0])}
                    </small>
                  )}
                </th>
                <td>
                  <div
                    style={{ display: "flex", alignItems: "center", gap: 10 }}
                  >
                    <span
                      style={{
                        font: "500 26px/32px var(--font-display)",
                        letterSpacing: "-0.015em",
                      }}
                    >
                      {entry.stock}
                    </span>
                    {entry.stock === 0 && (
                      <StatusPill tone="danger">Sin stock</StatusPill>
                    )}
                  </div>
                </td>
                <td>
                  {entry.listings.length === 0 ? (
                    "No se vende en ninguna publicación"
                  ) : (
                    <ul
                      style={{
                        display: "flex",
                        flexDirection: "column",
                        gap: 10,
                      }}
                    >
                      {entry.listings.map((listing) => (
                        <li
                          key={`${listing.publication_id}:${listing.variation_id}`}
                          style={{
                            display: "flex",
                            alignItems: "center",
                            justifyContent: "space-between",
                            gap: 16,
                          }}
                        >
                          <span style={{ minWidth: 0 }}>
                            {describe(listing)}
                            <small>
                              {listing.publication_id}
                              {listing.variation_id !== null && " · variación"}
                            </small>
                          </span>
                          <StatusPill tone={STATUS[listing.status].tone}>
                            {STATUS[listing.status].label}
                          </StatusPill>
                        </li>
                      ))}
                    </ul>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function describe(listing: StockEntry["listings"][number]): string {
  return listing.variation_label === null
    ? listing.title
    : `${listing.title}, ${listing.variation_label}`;
}
