#!/usr/bin/env python3
"""
Popocatépetl Live — Actualizador diario e histórico de data/reportes.json.

Compatible con v4.0 y v5.0:
- Conserva intactas las llaves existentes y el historial acumulado.
- Añade capas de viento opcionales (10 m, 700 hPa, 600 hPa y 500 hPa) y hora exacta.
- Solo utiliza biblioteca estándar de Python 3 (sin dependencias pip).

Endpoints integrados:
1. Open-Meteo Forecast (hoy / pronóstico):
   https://api.open-meteo.com/v1/forecast
2. Open-Meteo Historical Forecast (fechas pasadas con niveles hPa):
   https://historical-forecast-api.open-meteo.com/v1/forecast
3. Open-Meteo Archive / ERA5 (respaldo histórico superficie 10 m + lluvia):
   https://archive-api.open-meteo.com/v1/archive
4. NOAA Washington VAAC (solo para el día actual; no altera fechas históricas):
   - https://www.ospo.noaa.gov/products/atmosphere/vaac/popocatepetl/
   - https://www.ospo.noaa.gov/products/volcano/vaac/washington.html
   - https://www.ssd.noaa.gov/VAAC/messages.html
5. CENAPRED (configurable, sin URL fija no verificada):
   - --cenapred-url URL (o variable de entorno CENAPRED_URL)
   - --cenapred-file ruta.txt/.html (texto copiado del reporte oficial)
   - Overrides manuales CLI (--h-km, --so2-td, --exhalaciones, --tremor-min, --alerta)

Ejemplos:
  # Diario (compatible con GitHub Actions)
  python scripts/actualizar_reportes.py

  # Histórico por fecha y hora local CDMX
  python scripts/actualizar_reportes.py --date 2024-05-12 --hour 12

  # Rellenar los últimos 7 días hacia atrás
  python scripts/actualizar_reportes.py --backfill-days 7

  # Extraer datos volcánicos desde texto guardado de CENAPRED
  python scripts/actualizar_reportes.py --cenapred-file reporte_cenapred.txt

  # Prueba o carga manual sin internet
  python scripts/actualizar_reportes.py --offline --date 2026-12-29 --h-km 1.8 --so2-td 3400 --exhalaciones 52 --tremor-min 210 --alerta "Amarillo Fase 2"
"""

import argparse
import datetime as dt
import html as html_lib
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

LAT = 19.0231
LON = -98.6228
ELEV_CRATER_M = 5426
CRATER_KM = ELEV_CRATER_M / 1000.0
MIN_VAAC_FL = 178  # ~5,425 m (descarta niveles bajo la cota del cráter)
CDMX_OFFSET = dt.timedelta(hours=6)  # America/Mexico_City es UTC-6 todo el año desde 2022

USER_AGENT = "PopocatepetlLive-Updater/2.0 (+https://github.com/)"

OPEN_METEO_FORECAST = "https://api.open-meteo.com/v1/forecast"
OPEN_METEO_HIST_FORECAST = "https://historical-forecast-api.open-meteo.com/v1/forecast"
OPEN_METEO_ARCHIVE = "https://archive-api.open-meteo.com/v1/archive"

VAAC_URLS = (
    "https://www.ospo.noaa.gov/products/atmosphere/vaac/popocatepetl/",
    "https://www.ospo.noaa.gov/products/volcano/vaac/washington.html",
    "https://www.ssd.noaa.gov/VAAC/messages.html",
)

COMPASS_16 = [
    "N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE",
    "S", "SSW", "SW", "WSW", "W", "WNW", "NW", "NNW",
]
DIR_TO_DEG = {d: i * 22.5 for i, d in enumerate(COMPASS_16)}
PRESSURE_LEVELS = (700, 600, 500)


def resolve_default_json() -> Path:
    """Funciona ubicado en scripts/actualizar_reportes.py o en la raíz."""
    here = Path(__file__).resolve().parent
    candidates = [
        here.parent / "data" / "reportes.json",
        here / "data" / "reportes.json",
        here / "reportes.json",
    ]
    for path in candidates:
        if path.exists():
            return path
    return here.parent / "data" / "reportes.json" if here.name == "scripts" else here / "data" / "reportes.json"


def deg_to_compass(deg: float) -> str:
    idx = int(((deg % 360.0) + 11.25) // 22.5) % 16
    return COMPASS_16[idx]


def to_toward_deg(from_deg: float) -> float:
    """Convierte dirección meteorológica (DE DÓNDE viene) a HACIA DÓNDE sopla."""
    return round((float(from_deg) + 180.0) % 360.0, 1)


def validate_iso_date(date_str: str) -> dt.date:
    try:
        return dt.date.fromisoformat(date_str)
    except ValueError as exc:
        raise ValueError(f"Fecha inválida '{date_str}'. Usa formato YYYY-MM-DD.") from exc


def http_get_text(url: str, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        charset = resp.headers.get_content_charset() or "utf-8"
        return resp.read().decode(charset, errors="replace")


def pick_hourly_index(times: List[str], target_date: str, hour: int) -> Optional[int]:
    """Busca la hora exacta local YYYY-MM-DDTHH:00 en hourly.time."""
    if not times:
        return None
    wanted = f"{target_date}T{hour:02d}:00"
    if wanted in times:
        return times.index(wanted)
    prefix = f"{target_date}T"
    day_idxs = [i for i, t in enumerate(times) if t.startswith(prefix)]
    if not day_idxs:
        return None
    return min(day_idxs, key=lambda i: abs(int(times[i][11:13]) - hour))


def _first_valid_at(values: Optional[List[Any]], idx: Optional[int]) -> Optional[float]:
    if not values or idx is None or not (0 <= idx < len(values)):
        return None
    val = values[idx]
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _extract_wind_pair(
    hourly: Dict[str, Any],
    speed_key: str,
    dir_key: str,
    idx: Optional[int],
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    ws = _first_valid_at(hourly.get(speed_key), idx)
    wd_from = _first_valid_at(hourly.get(dir_key), idx)
    if ws is None or wd_from is None:
        return None, None, None
    return round(ws, 1), round(wd_from, 1), to_toward_deg(wd_from)


def _parse_open_meteo_payload(
    data: Dict[str, Any],
    target_date: str,
    hour: int,
    source_label: str,
    prefer_current: bool = False,
) -> Dict[str, Any]:
    cur = data.get("current") or {}
    hourly = data.get("hourly") or {}
    times = hourly.get("time") or []
    idx = pick_hourly_index(times, target_date, hour)

    out: Dict[str, Any] = {
        "meteo_fuente": source_label,
        "hora_muestra": times[idx] if (idx is not None and idx < len(times)) else f"{target_date}T{hour:02d}:00",
    }

    # Viento en superficie (10 m — usado en v5.0 para estancamiento de CO2)
    ws10, wd10_from, wd10_to = _extract_wind_pair(hourly, "wind_speed_10m", "wind_direction_10m", idx)
    if prefer_current and cur.get("wind_speed_10m") is not None and cur.get("wind_direction_10m") is not None:
        ws10 = round(float(cur["wind_speed_10m"]), 1)
        wd10_from = round(float(cur["wind_direction_10m"]), 1)
        wd10_to = to_toward_deg(wd10_from)
    if ws10 is not None and wd10_to is not None:
        out["viento_10m_kmh"] = ws10
        out["viento_10m_desde_deg"] = wd10_from
        out["viento_10m_hacia_deg"] = wd10_to
        out["viento_10m_dir_texto"] = deg_to_compass(wd10_to)

    # Capas de presión (700 hPa, 600 hPa, 500 hPa)
    for lvl in PRESSURE_LEVELS:
        ws_l, wd_l_from, wd_l_to = _extract_wind_pair(
            hourly, f"wind_speed_{lvl}hPa", f"wind_direction_{lvl}hPa", idx
        )
        if ws_l is not None and wd_l_to is not None:
            out[f"viento_{lvl}hpa_kmh"] = ws_l
            out[f"viento_{lvl}hpa_desde_deg"] = wd_l_from
            out[f"viento_{lvl}hpa_hacia_deg"] = wd_l_to
            out[f"viento_{lvl}hpa_dir_texto"] = deg_to_compass(wd_l_to)

    # Viento principal del simulador (prioridad: 500 hPa -> 600 hPa -> 700 hPa -> 10 m)
    chosen_lvl = None
    for lvl in (500, 600, 700):
        if f"viento_{lvl}hpa_kmh" in out:
            out["viento_kmh"] = out[f"viento_{lvl}hpa_kmh"]
            out["viento_desde_deg"] = out[f"viento_{lvl}hpa_desde_deg"]
            out["viento_hacia_deg"] = out[f"viento_{lvl}hpa_hacia_deg"]
            out["dir_texto"] = out[f"viento_{lvl}hpa_dir_texto"]
            chosen_lvl = f"{lvl}hPa"
            break
    if chosen_lvl is None and "viento_10m_kmh" in out:
        out["viento_kmh"] = out["viento_10m_kmh"]
        out["viento_desde_deg"] = out["viento_10m_desde_deg"]
        out["viento_hacia_deg"] = out["viento_10m_hacia_deg"]
        out["dir_texto"] = out["viento_10m_dir_texto"]
        chosen_lvl = "10m"

    if chosen_lvl is None:
        raise ValueError(f"Sin datos de viento válidos en {source_label} para {target_date}")
    out["viento_nivel_principal"] = chosen_lvl

    # Precipitación (mm/h) y pico diario
    rain = (
        float(cur["precipitation"])
        if (prefer_current and cur.get("precipitation") is not None)
        else _first_valid_at(hourly.get("precipitation"), idx)
    )
    if rain is not None:
        out["lluvia_mmh"] = round(rain, 2)

    day_rain = [
        float(v)
        for i, v in enumerate(hourly.get("precipitation") or [])
        if i < len(times) and times[i].startswith(f"{target_date}T") and v is not None
    ]
    if day_rain:
        out["lluvia_max_dia_mmh"] = round(max(day_rain), 2)

    return out


def fetch_open_meteo(target_date: str, today_cdmx: str, hour: int) -> Dict[str, Any]:
    """
    Elige el endpoint de Open-Meteo según la fecha:
    - Hoy: /v1/forecast (current + 4 capas + lluvia)
    - Futuro (+1 a +15 días): /v1/forecast con start_date/end_date
    - Pasado: primero historical-forecast-api (niveles hPa) y respaldo archive-api (10 m + lluvia)
    """
    d_target = validate_iso_date(target_date)
    d_today = validate_iso_date(today_cdmx)
    delta_days = (d_target - d_today).days

    hourly_full = (
        "precipitation,wind_speed_10m,wind_direction_10m,"
        "wind_speed_700hPa,wind_direction_700hPa,"
        "wind_speed_600hPa,wind_direction_600hPa,"
        "wind_speed_500hPa,wind_direction_500hPa"
    )
    hourly_surface = "precipitation,wind_speed_10m,wind_direction_10m"

    if delta_days > 15:
        raise ValueError(f"La fecha {target_date} supera el horizonte de pronóstico (+15 días).")

    if delta_days == 0:
        url = (
            f"{OPEN_METEO_FORECAST}?latitude={LAT}&longitude={LON}"
            f"&current=precipitation,wind_speed_10m,wind_direction_10m"
            f"&hourly={hourly_full}"
            f"&timezone=America%2FMexico_City&forecast_days=1"
        )
        data = json.loads(http_get_text(url))
        return _parse_open_meteo_payload(data, target_date, hour, "Open-Meteo Forecast", prefer_current=True)

    if delta_days > 0:
        url = (
            f"{OPEN_METEO_FORECAST}?latitude={LAT}&longitude={LON}"
            f"&hourly={hourly_full}"
            f"&start_date={target_date}&end_date={target_date}"
            f"&timezone=America%2FMexico_City"
        )
        data = json.loads(http_get_text(url))
        return _parse_open_meteo_payload(data, target_date, hour, "Open-Meteo Forecast (pronóstico)", prefer_current=False)

    errors: List[str] = []
    # 1) Historical Forecast API (niveles de presión 700/600/500 hPa)
    try:
        url_hf = (
            f"{OPEN_METEO_HIST_FORECAST}?latitude={LAT}&longitude={LON}"
            f"&hourly={hourly_full}"
            f"&start_date={target_date}&end_date={target_date}"
            f"&timezone=America%2FMexico_City"
        )
        data_hf = json.loads(http_get_text(url_hf))
        parsed = _parse_open_meteo_payload(data_hf, target_date, hour, "Open-Meteo Historical Forecast", prefer_current=False)
        if parsed.get("viento_nivel_principal") == "500hPa":
            return parsed
        errors.append(f"Historical Forecast sin 500 hPa (solo {parsed.get('viento_nivel_principal')})")
    except Exception as exc:
        errors.append(f"Historical Forecast: {exc}")

    # 2) Respaldo Archive API (ERA5 superficie 10 m + precipitación)
    try:
        url_ar = (
            f"{OPEN_METEO_ARCHIVE}?latitude={LAT}&longitude={LON}"
            f"&hourly={hourly_surface}"
            f"&start_date={target_date}&end_date={target_date}"
            f"&timezone=America%2FMexico_City"
        )
        data_ar = json.loads(http_get_text(url_ar))
        return _parse_open_meteo_payload(data_ar, target_date, hour, "Open-Meteo Archive (respaldo 10m)", prefer_current=False)
    except Exception as exc:
        errors.append(f"Archive: {exc}")

    raise RuntimeError("No se pudo obtener clima histórico -> " + " | ".join(errors))


def parse_vaac_text(text: str, source_url: str) -> Optional[Dict[str, Any]]:
    """Extrae altura (FL -> H_km sobre el cráter) y dirección cardinal desde aviso VAAC."""
    clean = html_lib.unescape(re.sub(r"<[^>]+>", " ", text))
    clean = re.sub(r"\s+", " ", clean)

    match = re.search(r"POPOCATEPETL.{0,1400}", clean, flags=re.IGNORECASE)
    snippet = match.group(0) if match else (clean if "popocatepetl" in source_url.lower() else "")
    if not snippet:
        return None

    fl_vals = [
        int(x) for x in re.findall(r"\bFL\s*(\d{3})\b", snippet, flags=re.IGNORECASE)
        if MIN_VAAC_FL <= int(x) <= 650
    ]
    h_km = None
    fl_max = None
    if fl_vals:
        fl_max = max(fl_vals)
        h_km = round(max(0.1, min(15.0, fl_max * 0.03048 - CRATER_KM)), 2)

    dir_match = re.search(
        r"\b(?:MOV(?:ING)?|TO|DRIFT(?:ING)?)\s+([NSWE]{1,3})\b",
        snippet,
        flags=re.IGNORECASE,
    )
    dir_txt = dir_match.group(1).upper() if dir_match and dir_match.group(1).upper() in DIR_TO_DEG else None

    if h_km is None and dir_txt is None:
        return None
    return {
        "H_km": h_km,
        "vaac_fl": f"FL{fl_max}" if fl_max else None,
        "vaac_dir_texto": dir_txt,
        "vaac_fuente": source_url,
    }


def fetch_noaa_vaac_popocatepetl() -> Optional[Dict[str, Any]]:
    """Consulta avisos públicos más recientes de NOAA Washington VAAC (solo hoy)."""
    for url in VAAC_URLS:
        try:
            raw = http_get_text(url, timeout=18)
        except Exception:
            continue

        parsed = parse_vaac_text(raw, url)
        if parsed:
            return parsed

        m_block = re.search(r"POPOCATEPETL.{0,1200}", raw, flags=re.IGNORECASE | re.DOTALL)
        search_html = m_block.group(0) if m_block else raw
        href_match = re.search(
            r'href=["\']([^"\']*(?:ARCH|POPO|TXT)[^"\']*\.(?:html?|txt))["\']',
            search_html,
            flags=re.IGNORECASE,
        )
        if href_match:
            link = urllib.parse.urljoin(url, href_match.group(1))
            try:
                msg = http_get_text(link, timeout=15)
                parsed_msg = parse_vaac_text(msg, link)
                if parsed_msg:
                    return parsed_msg
            except Exception:
                continue
    return None


def _parse_mx_number(num_str: str) -> float:
    s = num_str.strip().replace(" ", "")
    if "," in s and "." in s:
        s = s.replace(",", "")
    elif "," in s:
        parts = s.split(",")
        if all(len(p) == 3 for p in parts[1:]):
            s = s.replace(",", "")
        else:
            s = s.replace(",", ".")
    return float(s)


def parse_cenapred_text(text: str) -> Dict[str, Any]:
    """
    Parser heurístico para el texto del reporte diario del volcán Popocatépetl (CENAPRED).
    Extrae únicamente campos presentes en el texto; no inventa valores faltantes.
    """
    clean = html_lib.unescape(re.sub(r"<[^>]+>", " ", text))
    clean = re.sub(r"\s+", " ", clean)
    out: Dict[str, Any] = {}

    m_exh = re.search(r"(\d{1,4})\s+exhalacion(?:es)?\b", clean, flags=re.IGNORECASE)
    if m_exh:
        out["exhalaciones"] = int(m_exh.group(1))

    m_trem = re.search(
        r"(?:(\d{1,4}(?:[.,]\d+)?)\s*(?:min(?:utos?)?)\s+de\s+tremor|tremor(?:\s+\w+){0,5}\s+(\d{1,4}(?:[.,]\d+)?)\s*min)",
        clean,
        flags=re.IGNORECASE,
    )
    if m_trem:
        out["tremor_min"] = int(round(_parse_mx_number(m_trem.group(1) or m_trem.group(2))))

    m_so2 = re.search(
        r"(?:SO\s*2|bi[oó]xido\s+de\s+azufre|di[oó]xido\s+de\s+azufre).{0,60}?([\d.,]+)\s*(?:t(?:oneladas?)?(?:\s*/\s*d[ií]a|\s+diarias?|\s+por\s+d[ií]a)|t/d)",
        clean,
        flags=re.IGNORECASE,
    )
    if not m_so2:
        m_so2 = re.search(
            r"([\d.,]+)\s*(?:t(?:oneladas?)?(?:\s*/\s*d[ií]a|\s+diarias?|\s+por\s+d[ií]a)|t/d)\s+(?:de\s+)?(?:SO\s*2|bi[oó]xido\s+de\s+azufre|di[oó]xido\s+de\s+azufre)",
            clean,
            flags=re.IGNORECASE,
        )
    if m_so2:
        out["SO2_td"] = round(_parse_mx_number(m_so2.group(1)), 1)

    m_col = re.search(
        r"(?:columna|altura(?:\s+m[aá]xima)?|emisi[oó]n).{0,45}?([\d.,]+)\s*(km|kil[oó]metros?|m|metros?)\s+(?:sobre|de\s+altura)",
        clean,
        flags=re.IGNORECASE,
    )
    if m_col:
        raw_h = _parse_mx_number(m_col.group(1))
        h_km = raw_h / 1000.0 if m_col.group(2).lower() in ("m", "metro", "metros") else raw_h
        if 0.05 <= h_km <= 20.0:
            out["H_km"] = round(h_km, 2)

    m_alert = re.search(
        r"\b(Verde\s+Fase\s+[12]|Amarillo\s+Fase\s+[123]|Rojo\s+Fase\s+[12])\b",
        clean,
        flags=re.IGNORECASE,
    )
    if m_alert:
        words = m_alert.group(1).split()
        out["alerta"] = f"{words[0].capitalize()} Fase {words[2]}"

    m_dir = re.search(
        r"(?:direcci[oó]n|dispersi[oó]n|hacia\s+el)\s+(norte|noreste|noroeste|sur|sureste|suroeste|este|oeste|NNE|ENE|ESE|SSE|SSW|WSW|WNW|NNW|NE|NW|SE|SW|N|S|E|W)\b",
        clean,
        flags=re.IGNORECASE,
    )
    if m_dir:
        es_map = {
            "norte": "N", "noreste": "NE", "noroeste": "NW",
            "sur": "S", "sureste": "SE", "suroeste": "SW",
            "este": "E", "oeste": "W",
        }
        token = m_dir.group(1)
        d = es_map.get(token.lower(), token.upper())
        if d in DIR_TO_DEG:
            out["cenapred_dir_texto"] = d

    return out


def load_store(path: Path) -> Dict[str, Any]:
    if path.exists():
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("reportes"), list):
            return data
    return {
        "volcan": "Popocatépetl",
        "coordenadas": {"lat": LAT, "lon": LON, "elev_m": ELEV_CRATER_M},
        "schema_version": "4.0",
        "actualizado_utc": "",
        "reportes": [],
    }


def save_store_atomic(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def build_entry_for_date(
    target_date: str,
    today_cdmx: str,
    hour: int,
    reportes: List[Dict[str, Any]],
    args: argparse.Namespace,
    cenapred_parsed: Dict[str, Any],
    cenapred_source: Optional[str],
) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
    existing = next((r for r in reportes if r.get("fecha") == target_date), None)
    prev_candidates = [r for r in reportes if (r.get("fecha") or "") <= target_date]
    last_ref = existing or (prev_candidates[-1] if prev_candidates else (reportes[-1] if reportes else {}))

    is_today = target_date == today_cdmx

    # Valores numéricos seguros (en v4.0 JS Number(null) === 0 y rompería la simulación)
    entry: Dict[str, Any] = {
        "fecha": target_date,
        "H_km": float(last_ref.get("H_km", 1.2)),
        "SO2_td": float(last_ref.get("SO2_td", 3200)),
        "exhalaciones": int(last_ref.get("exhalaciones", 45)),
        "tremor_min": int(last_ref.get("tremor_min", 180)),
        "alerta": str(last_ref.get("alerta", "Amarillo Fase 2")),
        "dir_texto": str(last_ref.get("dir_texto", "NE")),
        "viento_kmh": float(last_ref.get("viento_kmh", 28.0)),
        "viento_hacia_deg": float(
            last_ref.get("viento_hacia_deg", DIR_TO_DEG.get(last_ref.get("dir_texto", "NE"), 45.0))
        ),
        "lluvia_mmh": float(last_ref.get("lluvia_mmh", 0.0)),
        "fuente": "Plantilla local",
        "calidad": "sin_conexion",
        "cenapred_estado": existing.get("cenapred_estado", "referencia_previa") if existing else ("referencia_previa" if last_ref else "plantilla"),
    }

    if existing:
        for k in (
            "viento_desde_deg", "viento_nivel_principal", "hora_muestra", "lluvia_max_dia_mmh",
            "viento_10m_kmh", "viento_10m_desde_deg", "viento_10m_hacia_deg", "viento_10m_dir_texto",
            "viento_700hpa_kmh", "viento_700hpa_desde_deg", "viento_700hpa_hacia_deg", "viento_700hpa_dir_texto",
            "viento_600hpa_kmh", "viento_600hpa_desde_deg", "viento_600hpa_hacia_deg", "viento_600hpa_dir_texto",
            "viento_500hpa_kmh", "viento_500hpa_desde_deg", "viento_500hpa_hacia_deg", "viento_500hpa_dir_texto",
            "vaac_fl", "vaac_dir_texto", "vaac_fuente", "cenapred_dir_texto",
        ):
            if k in existing:
                entry[k] = existing[k]

    fuentes: List[str] = []
    got_meteo = False
    got_vaac = False
    got_cenapred = False

    if not args.offline:
        try:
            meteo = dict(fetch_open_meteo(target_date, today_cdmx, hour))
            lvl_label = meteo.pop("meteo_fuente", "Open-Meteo")
            entry.update(meteo)
            fuentes.append(f"{lvl_label} ({meteo.get('viento_nivel_principal', '500hPa')})")
            got_meteo = True
        except Exception as exc:
            print(f"[AVISO] Open-Meteo falló para {target_date}: {exc}", file=sys.stderr)

        # NOAA VAAC solo se consulta para el día actual (evita mezclar avisos en fechas históricas)
        if is_today:
            try:
                vaac = fetch_noaa_vaac_popocatepetl()
                if vaac:
                    if vaac.get("H_km") is not None:
                        entry["H_km"] = vaac["H_km"]
                    if vaac.get("vaac_fl"):
                        entry["vaac_fl"] = vaac["vaac_fl"]
                    if vaac.get("vaac_fuente"):
                        entry["vaac_fuente"] = vaac["vaac_fuente"]
                    if vaac.get("vaac_dir_texto"):
                        entry["vaac_dir_texto"] = vaac["vaac_dir_texto"]
                        # Preservar grados exactos de Open-Meteo si está disponible
                        if not got_meteo:
                            entry["dir_texto"] = vaac["vaac_dir_texto"]
                            entry["viento_hacia_deg"] = DIR_TO_DEG[vaac["vaac_dir_texto"]]
                    fuentes.append("NOAA Washington VAAC")
                    got_vaac = True
            except Exception as exc:
                print(f"[AVISO] NOAA VAAC falló: {exc}", file=sys.stderr)

    # Datos CENAPRED (si se pasó URL o archivo local)
    if cenapred_parsed:
        for k in ("H_km", "SO2_td", "exhalaciones", "tremor_min", "alerta", "cenapred_dir_texto"):
            if k in cenapred_parsed:
                entry[k] = cenapred_parsed[k]
                got_cenapred = True
        if got_cenapred:
            if not got_meteo and "cenapred_dir_texto" in cenapred_parsed:
                entry["dir_texto"] = cenapred_parsed["cenapred_dir_texto"]
                entry["viento_hacia_deg"] = DIR_TO_DEG[cenapred_parsed["cenapred_dir_texto"]]
            entry["cenapred_estado"] = cenapred_source or "cenapred_parseado"
            fuentes.append("CENAPRED")

    # Overrides manuales CLI (máxima prioridad)
    manual_used = False
    for key, val in (
        ("H_km", args.h_km),
        ("SO2_td", args.so2_td),
        ("exhalaciones", args.exhalaciones),
        ("tremor_min", args.tremor_min),
        ("alerta", args.alerta),
        ("viento_kmh", args.viento_kmh),
        ("viento_10m_kmh", args.viento_10m_kmh),
        ("lluvia_mmh", args.lluvia_mmh),
    ):
        if val is not None:
            entry[key] = val
            manual_used = True
    if args.dir_texto is not None:
        d = args.dir_texto.strip().upper()
        if d not in DIR_TO_DEG:
            raise ValueError(f"Dirección cardinal inválida '{args.dir_texto}'. Usa: {', '.join(COMPASS_16)}")
        entry["dir_texto"] = d
        entry["viento_hacia_deg"] = DIR_TO_DEG[d]
        manual_used = True
    if manual_used:
        fuentes.append("Manual CLI")
        if any(v is not None for v in (args.so2_td, args.exhalaciones, args.tremor_min, args.alerta)):
            entry["cenapred_estado"] = "manual_cli"

    tags: List[str] = []
    if got_vaac:
        tags.append("vaac")
    if got_cenapred:
        tags.append("cenapred")
    if got_meteo:
        tags.append("openmeteo" if entry.get("viento_nivel_principal") == "500hPa" else "openmeteo_parcial")
    if manual_used:
        tags.append("manual")

    if tags:
        entry["calidad"] = ("auto_" if (got_vaac or got_meteo or got_cenapred) else "") + "+".join(tags)
    else:
        entry["calidad"] = existing.get("calidad", "sin_conexion") if existing else "sin_conexion"

    entry["fuente"] = " + ".join(fuentes) if fuentes else str(last_ref.get("fuente", "Plantilla local"))
    return entry, existing


def main() -> None:
    default_json = resolve_default_json()
    parser = argparse.ArgumentParser(
        description="Actualiza data/reportes.json (diario e histórico) sin borrar historial previo."
    )
    parser.add_argument("--file", type=Path, default=default_json, help=f"Ruta a reportes.json (default: {default_json})")
    parser.add_argument("--date", type=str, default=None, help="Fecha YYYY-MM-DD (default: hoy CDMX)")
    parser.add_argument("--hour", type=int, default=None, help="Hora local CDMX 0-23 (default: actual hoy / 12 histórico)")
    parser.add_argument("--backfill-days", type=int, default=0, help="Descargar N días hacia atrás incluyendo --date")
    parser.add_argument("--max-days", type=int, default=365, help="Máximo de días a conservar (default: 365)")
    parser.add_argument("--dry-run", action="store_true", help="Muestra resultado sin escribir en disco")
    parser.add_argument("--offline", action="store_true", help="Omite peticiones HTTP")

    parser.add_argument("--cenapred-url", type=str, default=os.environ.get("CENAPRED_URL"), help="URL oficial CENAPRED (o variable CENAPRED_URL)")
    parser.add_argument("--cenapred-file", type=Path, default=None, help="Archivo .txt/.html con texto del reporte CENAPRED")

    parser.add_argument("--h-km", type=float, default=None, help="Altura columna sobre cráter (km)")
    parser.add_argument("--so2-td", type=float, default=None, help="SO2 (t/día)")
    parser.add_argument("--exhalaciones", type=int, default=None, help="Conteo de exhalaciones")
    parser.add_argument("--tremor-min", type=int, default=None, help="Minutos totales de tremor")
    parser.add_argument("--alerta", type=str, default=None, help="Semáforo volcánico (ej. 'Amarillo Fase 2')")
    parser.add_argument("--dir-texto", type=str, default=None, help="Dirección cardinal hacia donde sopla (ej. NE)")
    parser.add_argument("--viento-kmh", type=float, default=None, help="Viento en altura (km/h)")
    parser.add_argument("--viento-10m-kmh", type=float, default=None, help="Viento en superficie 10 m (km/h)")
    parser.add_argument("--lluvia-mmh", type=float, default=None, help="Precipitación (mm/h)")
    args = parser.parse_args()

    now_utc = dt.datetime.now(dt.timezone.utc)
    now_cdmx = now_utc - CDMX_OFFSET
    today_cdmx = now_cdmx.strftime("%Y-%m-%d")
    end_date_str = args.date or today_cdmx
    end_date = validate_iso_date(end_date_str)

    if args.hour is not None and not (0 <= args.hour <= 23):
        raise ValueError("--hour debe estar entre 0 y 23.")
    if args.backfill_days < 0:
        raise ValueError("--backfill-days no puede ser negativo.")

    dates = [
        (end_date - dt.timedelta(days=offset)).isoformat()
        for offset in range(args.backfill_days, -1, -1)
    ]

    cenapred_parsed: Dict[str, Any] = {}
    cenapred_source: Optional[str] = None
    if args.cenapred_file:
        text = args.cenapred_file.read_text(encoding="utf-8", errors="replace")
        cenapred_parsed = parse_cenapred_text(text)
        cenapred_source = f"archivo:{args.cenapred_file.name}"
    elif args.cenapred_url and not args.offline:
        try:
            text = http_get_text(args.cenapred_url, timeout=20)
            cenapred_parsed = parse_cenapred_text(text)
            cenapred_source = "cenapred_url"
        except Exception as exc:
            print(f"[AVISO] No se pudo leer --cenapred-url: {exc}", file=sys.stderr)

    store = load_store(args.file)
    reportes: List[Dict[str, Any]] = store["reportes"]

    updated_entries = []
    for d_str in dates:
        is_target_final = d_str == end_date_str
        use_hour = args.hour if args.hour is not None else (now_cdmx.hour if d_str == today_cdmx else 12)
        entry, existing = build_entry_for_date(
            target_date=d_str,
            today_cdmx=today_cdmx,
            hour=use_hour,
            reportes=reportes,
            args=args if is_target_final else argparse.Namespace(
                offline=args.offline, h_km=None, so2_td=None, exhalaciones=None,
                tremor_min=None, alerta=None, dir_texto=None, viento_kmh=None,
                viento_10m_kmh=None, lluvia_mmh=None,
            ),
            cenapred_parsed=cenapred_parsed if is_target_final else {},
            cenapred_source=cenapred_source if is_target_final else None,
        )
        if existing:
            existing.update(entry)
        else:
            reportes.append(entry)
        updated_entries.append(entry)

    reportes.sort(key=lambda r: r.get("fecha", ""))
    store["reportes"] = reportes[-max(1, args.max_days):]
    store["actualizado_utc"] = now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")

    print(json.dumps(updated_entries if len(updated_entries) > 1 else updated_entries[0], ensure_ascii=False, indent=2))
    if not args.dry_run:
        save_store_atomic(args.file, store)
        print(f"Guardado en: {args.file} (total registros: {len(store['reportes'])})")
    else:
        print("[dry-run] No se modificó el archivo.")


if __name__ == "__main__":
    main()
