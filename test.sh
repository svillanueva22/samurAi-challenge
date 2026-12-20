#!/usr/bin/env bash
# Corre los tests del servicio (pytest) y del panel (Vitest). Sale con error si falla alguno.
set -u
cd "$(dirname "$0")"

# La venv tiene otra estructura en Windows (Scripts/) que en Linux y macOS (bin/).
if [ -x backend/.venv/Scripts/python.exe ]; then
  python=.venv/Scripts/python.exe
elif [ -x backend/.venv/bin/python ]; then
  python=.venv/bin/python
else
  echo "Falta backend/.venv. Mirá 'Instalación' en el README." >&2
  exit 1
fi
if [ ! -d frontend/node_modules ]; then
  echo "Falta frontend/node_modules. Corré 'cd frontend && npm install'." >&2
  exit 1
fi

failed=()
echo "== Servicio (pytest)"
(cd backend && "$python" -m pytest) || failed+=(servicio)
echo "== Panel (Vitest)"
(cd frontend && npm test) || failed+=(panel)

if [ ${#failed[@]} -gt 0 ]; then
  echo "Fallaron los tests de: ${failed[*]}" >&2
  exit 1
fi
echo "Todos los tests pasaron."
