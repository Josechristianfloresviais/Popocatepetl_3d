#!/usr/bin/env bash
cd "$(dirname "$0")"
echo "Iniciando Popocatépetl Live v3.2 en http://localhost:8000 ..."
(sleep 1 && (xdg-open http://localhost:8000 || open http://localhost:8000) >/dev/null 2>&1) &
python3 -m http.server 8000
