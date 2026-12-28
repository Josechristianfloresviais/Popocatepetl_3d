import datetime as dt
import json
import pathlib
import re
import urllib.request

JSON_PATH = pathlib.Path("data/reportes.json")
CRATER_FT = 17779  # ~5,419 m s. n. m.


def load_data():
    if JSON_PATH.exists():
        return json.loads(JSON_PATH.read_text(encoding="utf-8"))
    return {}


def fetch_text(url, timeout=20):
    req = urllib.request.Request(url, headers={"User-Agent": "PopoLive3D-Updater/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", errors="ignore")


def try_parse_vaac_height_km():
    """Intenta leer el aviso VAAC más reciente del Popocatépetl."""
    url = "https://www.ospo.noaa.gov/products/atmosphere/vaac/popocatepetl/"
    try:
        html = fetch_text(url)
        fls = [int(x) for x in re.findall(r"\bFL(\d{3})\b", html)]
        if fls:
            top_ft = max(fls[:4]) * 100
            h_km = round(max(0.1, (top_ft - CRATER_FT) * 0.0003048), 2)
            return h_km, f"VAAC NOAA (FL{top_ft // 100})"
    except Exception:
        pass
    return None, None


def main():
    data = load_data()
    hoy = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=6)).strftime("%Y-%m-%d")

    entry = data.get(hoy, {})
    h_km, h_src = try_parse_vaac_height_km()
    if h_km is not None:
        entry["H_km"] = h_km
        entry.setdefault("alerta", "Amarillo Fase 2")
        entry["fuente"] = h_src
        entry["calidad"] = "medido"
        entry["actualizado_utc"] = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
        data[hoy] = entry

    JSON_PATH.parent.mkdir(parents=True, exist_ok=True)
    ordered = dict(sorted(data.items()))
    JSON_PATH.write_text(json.dumps(ordered, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
