import type { Publication } from "../../api/types";
import { Callout } from "../../ui/Callout";

/** Publications where some variation has no SKU: the service cannot track their stock. */
export function NoSkuCallout({
  publications,
}: {
  publications: Publication[];
}) {
  const many = publications.length > 1;
  const title = many
    ? `${publications.length} publicaciones no descuentan stock.`
    : "1 publicación no descuenta stock.";
  return (
    <Callout badge="Sin SKU" title={title}>
      {publications.map((p) => `${p.id}, ${p.title}`).join("; ")}.{" "}
      {many ? "Cargales" : "Cargale"} el SKU en{" "}
      <span className="sa-mark-ml">Mercado Libre</span> para que{" "}
      {many ? "las" : "la"} sigamos.
    </Callout>
  );
}
