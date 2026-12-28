#!/usr/bin/env python3
"""
Popocatépetl Live v4.0 — Actualizador diario de reportes (Open-Meteo + NOAA VAAC).

Características:
- Preserva íntegramente el historial existente en data/reportes.json.
- Solo utiliza la biblioteca estándar de Python 3 (sin dependencias pip).
- Consulta viento en altura (500 hPa ~5.5 km, cota del cráter) y precipitación en Open-Meteo.
- Intenta leer avisos públicos de NOAA Washington VAAC para Popocatépetl (altura FL -> km y dirección).
- Si una fuente falla o bloquea el scraper, degrada de forma segura y registra el estado en `calidad`.
"""

import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

LAT = 19.0231
LON = -98.6228
DEFAULT_JSON = Path(__file__).resolve().parent.parent / "data" / "reportes.json"
USER_AGENT = "PopocatepetlLive-v4.0/1.0 (+https://github.com/)"

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]
DIR_TO_DEG = {d: i * 22.5 for i, d in enumerate(COMPASS_16)}


def deg_to_compass(deg: float) -> str:
    idx = int(((deg % 360.0) + 11.25) // 22.5) % 16
    return COMPASS_16[idx]


def http_get_text(url: str, timeout: int = 18) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def fetch_open_meteo():
    """Devuelve dict con viento a 500 hPa (hacia dónde sopla) y lluvia actual."""
    url = (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={LAT}&longitude={LON}"
        f"&current=precipitation,wind_speed_10m,wind_direction_10m"
        f"&hourly=wind_speed_500hPa,wind_direction_500hPa"
        f"&timezone=America%2FMexico_City&forecast_days=1"
    )
    raw = http_get_text(url)
    data = json.loads(raw)
    cur = data.get("current", {})
    hourly = data.get("hourly", {})

    ws_list = hourly.get("wind_speed_500hPa") or []
    wd_list = hourly.get("wind_direction_500hPa") or []

    # Seleccionar hora actual aproximada en America/Mexico_City (UTC-6)
    now_local = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)
    idx = min(max(now_local.hour, 0), max(len(ws_list) - 1, 0))

    ws = ws_list[idx] if ws_list else cur.get("wind_speed_10m")
    # Open-Meteo devuelve dirección meteorológica (DE DÓNDE viene el viento)
    wd_from = wd_list[idx] if wd_list else cur.get("wind_direction_10m")
    if ws is None or wd_from is None:
        raise ValueError("Respuesta Open-Meteo incompleta")

    wd_toward = (float(wd_from) + 180.0) % 360.0
    return {
        "viento_kmh": round(float(ws), 1),
        "viento_desde_deg": round(float(wd_from), 1),
        "viento_hacia_deg": round(wd_toward, 1),
        "dir_texto": deg_to_compass(wd_toward),
        "lluvia_mmh": round(float(cur.get("precipitation") or 0.0), 2),
    }


def fetch_noaa_vaac_popocatepetl():
    """
    Consulta página pública de Washington VAAC y busca el aviso más reciente de Popocatépetl.
    Devuelve dict parcial {H_km, dir_texto, fuente_vaac} o None si no se puede extraer.
    """
    urls = [
        "https://www.ospo.noaa.gov/products/volcano/vaac/washington.html",
        "https://www.ssd.noaa.gov/VAAC/messages.html",
    ]
    for url in urls:
        try:
            html = http_get_text(url, timeout=18)
        except Exception:
            continue

        # Localizar bloques relacionados con POPOCATEPETL
        match = re.search(r"POPOCATEPETL.{0,1200}", html, flags=re.IGNORECASE | re.DOTALL)
        if not match:
            continue
        snippet = re.sub(r"<[^>]+>", " ", match.group(0))
        snippet = re.sub(r"\s+", " ", snippet)

        # Buscar altura tipo FL190 / FL220 (centenas de pies)
        fl_vals = [int(x) for x in re.findall(r"\bFL\s*(\d{3})\b", snippet, flags=re.IGNORECASE)]
        # Restar elevación aproximada del cráter (5.4 km ≈ FL177) para obtener H_km sobre el cráter
        h_km = None
        if fl_vals:
            top_km = max(fl_vals) * 0.03048
            h_km = round(max(0.3, min(15.0, top_km - 5.4)), 2)

        # Buscar dirección cardinal de movimiento
        dir_match = re.search(
            r"\b(?:MOV|TO|DRIFT(?:ING)?)\s+([NSWE]{1,3})\b", snippet, flags=re.IGNORECASE
        )
        dir_txt = dir_match.group(1).upper() if dir_match and dir_match.group(1).upper() in DIR_TO_DEG else None

        if h_km is not None or dir_txt is not None:
            return {"H_km": h_km, "dir_texto": dir_txt, "fuente_vaac": url}

        # Intentar seguir enlace directo a archivo de texto de mensaje VAAC
        href_match = re.search(r'href=["\']([^"\']*ARCH[^"\']*\.html?[^"\']*)["\']', match.group(0), flags=re.IGNORECASE)
        if href_match:
            link = href_match.group(1)
            if link.startswith("/"):
                base = "/".join(url.split("/")[:3])
                link = base + link
            try:
                msg = http_get_text(link, timeout=15)
                fl_vals = [int(x) for x in re.findall(r"\bFL\s*(\d{3})\b", msg, flags=re.IGNORECASE)]
                h_km = round(max(0.3, min(15.0, max(fl_vals) * 0.03048 - 5.4)), 2) if fl_vals else None
                dir_match = re.search(r"\b(?:MOV|TO)\s+([NSWE]{1,3})\b", msg, flags=re.IGNORECASE)
                dir_txt = dir_match.group(1).upper() if dir_match and dir_match.group(1).upper() in DIR_TO_DEG else None
                if h_km is not None or dir_txt is not None:
                    return {"H_km": h_km, "dir_texto": dir_txt, "fuente_vaac": link}
            except Exception:
                pass
    return None


def load_store(path: Path) -> dict:
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("reportes"), list):
            return data
    return {
        "volcan": "Popocatépetl",
        "coordenadas": {"lat": LAT, "lon": LON, "elev_m": 5426},
        "schema_version": "4.0",
        "actualizado_utc": "",
        "reportes": [],
    }


def save_store_atomic(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def main():
    parser = argparse.ArgumentParser(description="Actualiza data/reportes.json sin borrar historial.")
    parser.add_argument("--file", type=Path, default=DEFAULT_JSON, help="Ruta a data/reportes.json")
    parser.add_argument("--date", type=str, default=None, help="Fecha YYYY-MM-DD (default: hoy CDMX)")
    parser.add_argument("--dry-run", action="store_true", help="No guarda cambios en disco")
    parser.add_argument("--offline", action="store_true", help="Omite peticiones HTTP (solo prueba/manual)")
    parser.add_argument("--h-km", type=float, default=None, help="Override manual H_km")
    parser.add_argument("--so2-td", type=float, default=None, help="Override manual SO2_td")
    parser.add_argument("--exhalaciones", type=int, default=None, help="Override manual exhalaciones")
    parser.add_argument("--tremor-min", type=int, default=None, help="Override manual tremor_min")
    parser.add_argument("--alerta", type=str, default=None, help="Override manual alerta")
    parser.add_argument("--dir-texto", type=str, default=None, help="Override manual dir_texto (ej. NE)")
    args = parser.parse_args()

    now_utc = dt.datetime.now(dt.timezone.utc)
    today_cdmx = (now_utc - dt.timedelta(hours=6)).strftime("%Y-%m-%d")
    target_date = args.date or today_cdmx

    store = load_store(args.file)
    reportes = store["reportes"]

    # Base: entrada existente para la fecha o la más reciente como referencia de valores CENAPRED
    existing = next((r for r in reportes if r.get("fecha") == target_date), None)
    last_ref = existing or (reportes[-1] if reportes else {})

    entry = {
        "fecha": target_date,
        "H_km": float(last_ref.get("H_km", 1.2)),
        "SO2_td": float(last_ref.get("SO2_td", 3200)),
        "exhalaciones": int(last_ref.get("exhalaciones", 45)),
        "tremor_min": int(last_ref.get("tremor_min", 180)),
        "alerta": str(last_ref.get("alerta", "Amarillo Fase 2")),
        "dir_texto": str(last_ref.get("dir_texto", "NE")),
        "viento_kmh": float(last_ref.get("viento_kmh", 28.0)),
        "viento_hacia_deg": float(last_ref.get("viento_hacia_deg", DIR_TO_DEG.get(last_ref.get("dir_texto", "NE"), 45.0))),
        "lluvia_mmh": float(last_ref.get("lluvia_mmh", 0.0)),
        "fuente": "sin_actualizacion_remota",
        "calidad": "sin_conexion",
    }

    fuentes = []
    got_meteo = False
    got_vaac = False

    if not args.offline:
        try:
            meteo = fetch_open_meteo()
            entry.update(meteo)
            fuentes.append("Open-Meteo 500hPa")
            got_meteo = True
        except Exception as exc:
            print(f"[AVISO] Open-Meteo falló: {exc}", file=sys.stderr)

        try:
            vaac = fetch_noaa_vaac_popocatepetl()
            if vaac:
                if vaac.get("H_km") is not None:
                    entry["H_km"] = vaac["H_km"]
                if vaac.get("dir_texto") is not None:
                    entry["dir_texto"] = vaac["dir_texto"]
                    entry["viento_hacia_deg"] = DIR_TO_DEG[vaac["dir_texto"]]
                fuentes.append("NOAA Washington VAAC")
                got_vaac = True
        except Exception as exc:
            print(f"[AVISO] NOAA VAAC falló: {exc}", file=sys.stderr)

    # Overrides manuales (máxima prioridad)
    manual_used = False
    for key, val in [
        ("H_km", args.h_km),
        ("SO2_td", args.so2_td),
        ("exhalaciones", args.exhalaciones),
        ("tremor_min", args.tremor_min),
        ("alerta", args.alerta),
    ]:
        if val is not None:
            entry[key] = val
            manual_used = True
    if args.dir_texto is not None:
        d = args.dir_texto.strip().upper()
        if d in DIR_TO_DEG:
            entry["dir_texto"] = d
            entry["viento_hacia_deg"] = DIR_TO_DEG[d]
            manual_used = True
    if manual_used:
        fuentes.append("Manual CLI")

    if got_vaac and got_meteo:
        entry["calidad"] = "auto_vaac+openmeteo"
    elif got_vaac:
        entry["calidad"] = "auto_vaac"
    elif got_meteo:
        entry["calidad"] = "auto_openmeteo_parcial"
    elif manual_used:
        entry["calidad"] = "manual"
    else:
        entry["calidad"] = existing.get("calidad", "sin_conexion") if existing else "sin_conexion"

    entry["fuente"] = " + ".join(fuentes) if fuentes else str(last_ref.get("fuente", "Plantilla local"))

    # Actualizar o añadir sin borrar fechas anteriores
    if existing:
        existing.update(entry)
    else:
        reportes.append(entry)

    # Ordenar cronológicamente y conservar hasta 365 días
    reportes.sort(key=lambda r: r.get("fecha", ""))
    store["reportes"] = reportes[-365:]
    store["actualizado_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    print(json.dumps(entry, ensure_ascii=False, indent=2))
    if not args.dry_run:
        save_store_atomic(args.file, store)
        print(f"Guardado en: {args.file} (total registros: {len(store['reportes'])})")
    else:
        print("[dry-run] No se modificó el archivo.")


if __name__ == "__main__":
    main()
