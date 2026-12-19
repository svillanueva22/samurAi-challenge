#!/usr/bin/env python3
"""
Mock mínimo de la API de Mercado Libre para el desafío técnico.
Python 3.8+, sin dependencias externas.

  python mock_meli.py serve [--port 8080]
      Levanta la API mock:
        GET /orders/{id}   -> orders/{id}.json   (404 si no existe)
        GET /items/{id}    -> el ítem de items.json con ese id (404 si no existe)
        GET /items         -> items.json completo
        GET /stock         -> stock.json

  python mock_meli.py fire --url http://localhost:3000/webhooks/meli [--delay 0.2]
      Dispara las notificaciones de notifications.jsonl contra tu webhook, en orden,
      como POST con body JSON (igual que lo hace Meli). Espera un 2xx; si tu servicio
      responde otra cosa, lo marca pero sigue.

Órdenes que cambian de estado: algunas órdenes tienen varias versiones en
orders/_versions/{id}/1.json, 2.json, ... (por ejemplo: primero paga, después cancelada).
`fire` guarda en .cursor el `sent` de la última notificación disparada y `serve` devuelve
la última versión cuyo `last_updated` es anterior a ese momento, igual que la API real:
lo que ves depende de cuándo preguntás. Sin .cursor, devuelve la versión final.
"""
import argparse, json, os, sys, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, HTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CURSOR = os.path.join(HERE, ".cursor")


def _utc(iso):
    from datetime import datetime, timezone
    return datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)


def read_order(order_id, cursor=None):
    """Devuelve la orden vigente en el instante `cursor` (ISO) o la final si no hay cursor."""
    vdir = os.path.join(HERE, "orders", "_versions", str(order_id))
    if cursor and os.path.isdir(vdir):
        versions = []
        for name in sorted(os.listdir(vdir), key=lambda n: int(n.split(".")[0])):
            with open(os.path.join(vdir, name), encoding="utf-8") as f:
                versions.append(json.load(f))
        visible = [v for v in versions if _utc(v["last_updated"]) <= _utc(cursor)]
        return (visible or versions[:1])[-1]
    fp = os.path.join(HERE, "orders", f"{order_id}.json")
    if not os.path.exists(fp):
        return None
    with open(fp, encoding="utf-8") as f:
        return json.load(f)


def load_items():
    with open(os.path.join(HERE, "items.json"), encoding="utf-8") as f:
        return {it["id"]: it for it in json.load(f)}


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _not_found(self, kind, id_):
        self._json(404, {"message": f"{kind} with id {id_} not found", "error": "not_found", "status": 404, "cause": []})

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        parts = [p for p in path.split("/") if p]
        if parts[:1] == ["orders"] and len(parts) == 2:
            cursor = open(CURSOR).read().strip() if os.path.exists(CURSOR) else None
            order = read_order(parts[1], cursor)
            return self._json(200, order) if order else self._not_found("Order", parts[1])
        if parts == ["items"]:
            return self._json(200, list(load_items().values()))
        if parts[:1] == ["items"] and len(parts) == 2:
            it = load_items().get(parts[1])
            return self._json(200, it) if it else self._not_found("Item", parts[1])
        if parts == ["stock"]:
            with open(os.path.join(HERE, "stock.json"), encoding="utf-8") as f:
                return self._json(200, json.load(f))
        return self._json(404, {"message": "resource not found", "error": "not_found", "status": 404})

    def log_message(self, fmt, *args):
        sys.stderr.write("[mock] %s %s\n" % (self.command, self.path))


def serve(port):
    print(f"Mock Meli API escuchando en http://localhost:{port}  (Ctrl+C para parar)")
    HTTPServer(("0.0.0.0", port), Handler).serve_forever()


def fire(url, delay):
    try:
        fire_notifications_in_order(url, delay)
    finally:
        if os.path.exists(CURSOR):
            os.remove(CURSOR)                 # a partir de acá el mock devuelve el estado final, aunque se corte con Ctrl+C


def fire_notifications_in_order(url, delay):
    with open(os.path.join(HERE, "notifications.jsonl"), encoding="utf-8") as f:
        notifs = [json.loads(l) for l in f if l.strip()]
    ok = fail = 0
    for i, n in enumerate(notifs, 1):
        with open(CURSOR, "w") as c:          # el mock responde con el estado vigente a este momento
            c.write(n["sent"])
        body = json.dumps(n).encode("utf-8")
        req = urllib.request.Request(url, data=body, method="POST", headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                status = r.status
        except urllib.error.HTTPError as e:
            status = e.code
        except Exception as e:
            print(f"[{i:02d}/{len(notifs)}] {n['topic']:<10} {n['resource']:<28} -> ERROR {e}")
            fail += 1
            time.sleep(delay)
            continue
        mark = "ok " if 200 <= status < 300 else "!! "
        ok += status < 300
        fail += status >= 300
        print(f"[{i:02d}/{len(notifs)}] {mark}{status} {n['topic']:<10} {n['resource']:<28} attempts={n['attempts']}")
        time.sleep(delay)
    print(f"\nListo: {ok} aceptadas, {fail} rechazadas/errores.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve"); s.add_argument("--port", type=int, default=8080)
    f = sub.add_parser("fire"); f.add_argument("--url", required=True); f.add_argument("--delay", type=float, default=0.2)
    a = p.parse_args()
    if a.cmd == "serve":
        serve(a.port)
    else:
        fire(a.url, a.delay)
