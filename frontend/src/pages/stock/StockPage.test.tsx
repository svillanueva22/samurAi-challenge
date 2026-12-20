import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http } from "msw";
import { describe, expect, it } from "vitest";

import { API, pageResponse, server } from "../../test/server";
import {
  makeListing,
  makePublication,
  makeStockEntry,
  makeVariation,
} from "../../test/data";
import { renderApp } from "../../test/renderApp";

const shirt = (
  variation_id: number,
  label: string,
  status: "active" | "paused",
) =>
  makeListing({
    publication_id: "MLA1",
    variation_id,
    title: "Remera lisa algodón",
    variation_label: label,
    status,
  });

function serveStock() {
  server.use(
    http.get(`${API}/stock`, () =>
      pageResponse([
        makeStockEntry({
          sku: "REM-NEG-M",
          stock: 0,
          listings: [shirt(1, "Negro / M", "paused")],
        }),
        makeStockEntry({
          sku: "REM-BLA-M",
          stock: 4,
          listings: [shirt(2, "Blanco / M", "active")],
        }),
        makeStockEntry({
          sku: "BOT-ACE-750",
          stock: 9,
          listings: [
            makeListing({ publication_id: "MLA2", title: "Botella térmica" }),
            makeListing({
              publication_id: "MLA3",
              title: "Botella de acero",
              status: "paused",
            }),
          ],
        }),
      ]),
    ),
  );
}

describe("Stock", () => {
  it("shows a SKU sold in several publications with each status", async () => {
    serveStock();
    renderApp("/stock");

    const row = (
      await screen.findByRole("rowheader", { name: /BOT-ACE-750/ })
    ).closest("tr")!;
    const items = within(row).getAllByRole("listitem");

    expect(items).toHaveLength(2);
    expect(within(items[0]).getByText("Activa")).toBeInTheDocument();
    expect(within(items[1]).getByText("Pausada")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent(
      "Te quedaste sin stock de 1 SKU",
    );
  });

  it("tells a paused variation apart from an active one in the same publication", async () => {
    serveStock();
    renderApp("/stock");

    const out = (
      await screen.findByRole("rowheader", { name: /REM-NEG-M/ })
    ).closest("tr")!;
    const inStock = screen
      .getByRole("rowheader", { name: /REM-BLA-M/ })
      .closest("tr")!;

    expect(within(out).getByText("Pausada")).toBeInTheDocument();
    expect(within(out).getByText("Sin stock")).toBeInTheDocument();
    expect(within(out).getByText(/MLA1 · variación/)).toBeInTheDocument();
    expect(within(inStock).getByText("Activa")).toBeInTheDocument();
    expect(
      screen.getByText(
        "Pausamos 1 publicación y 1 variación. Se reactivan solas si vuelve el stock.",
      ),
    ).toBeInTheDocument();
  });

  it("filters SKUs by stock", async () => {
    serveStock();
    renderApp("/stock");
    await screen.findByRole("rowheader", { name: /REM-NEG-M/ });

    await userEvent.click(screen.getByRole("button", { name: /Sin stock/ }));

    expect(
      screen.getByRole("rowheader", { name: /REM-NEG-M/ }),
    ).toBeInTheDocument();
    expect(
      screen.queryByRole("rowheader", { name: /BOT-ACE-750/ }),
    ).not.toBeInTheDocument();

    await userEvent.click(screen.getByRole("button", { name: /Con stock/ }));

    expect(
      screen.queryByRole("rowheader", { name: /REM-NEG-M/ }),
    ).not.toBeInTheDocument();
    expect(
      screen.getByRole("rowheader", { name: /BOT-ACE-750/ }),
    ).toBeInTheDocument();
  });

  it("warns about publications without SKU only when there are some", async () => {
    serveStock();
    renderApp("/stock");
    await screen.findByRole("rowheader", { name: /REM-NEG-M/ });
    expect(screen.queryByText("Sin SKU")).not.toBeInTheDocument();
  });

  it("lists the publications without SKU", async () => {
    serveStock();
    server.use(
      http.get(`${API}/items`, () =>
        pageResponse([
          makePublication({
            id: "MLA9",
            title: "Funda transparente",
            variations: [makeVariation({ sku: null })],
          }),
          makePublication({ id: "MLA10", title: "Con SKU" }),
        ]),
      ),
    );
    renderApp("/stock");

    expect(
      await screen.findByText("1 publicación no descuenta stock."),
    ).toBeInTheDocument();
    expect(screen.getByText(/MLA9, Funda transparente/)).toBeInTheDocument();
  });
});
