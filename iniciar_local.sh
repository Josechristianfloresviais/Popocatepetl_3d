#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
PORT="${1:-8080}"
echo "==================================================="
echo "  Popocatépetl Live v4.0 — Servidor local"
echo "  Abre en tu navegador: http://localhost:${PORT}/index.html"
echo "==================================================="
if command -v python3 >/dev/null 2>&1; then
  exec python3 -m http.server "${PORT}" --bind 0.0.0.0
elif command -v python >/dev/null 2>&1; then
  exec python -m http.server "${PORT}" --bind 0.0.0.0
else
  echo "Error: no se encontró python3 ni python." >&2
  exit 1
fi
