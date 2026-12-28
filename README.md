# Popocatépetl Live v3.2 — Escritorio y Teléfono (PWA)

## 1. Correr en tu computadora (Windows)
1. Descomprime esta carpeta.
2. Haz doble clic en **`iniciar_local.bat`** (usa Python para servir en `http://localhost:8000` y evita bloqueos CORS con `data/reportes.json` y el Service Worker).
3. En la esquina superior derecha tienes el selector **`Auto | PC | Tel`**:
   - **`PC`**: vista completa de escritorio.
   - **`Tel`**: abre la app dentro de un marco interactivo de **`390×844 px`** para probarla exactamente como en iPhone/Android (usa **`← Volver a Escritorio`** para regresar).
   - **`Auto`**: cambia automáticamente según el ancho de pantalla.

## 2. Subir a GitHub Pages (con actualización automática diaria)
1. Sube **todo el contenido** de `Popocatepetl_Live_v3_2/` (incluyendo la carpeta oculta `.github/`) a la raíz de tu repositorio `Popocatepetl_3d`.
2. Recarga la página publicada con **`Ctrl + Shift + R`** la primera vez para que el Service Worker actualice la caché (`popo-v3-2-pwa-1`).
3. Ve a **GitHub → Actions → Actualizar reportes Popocatépetl → Run workflow** para probar la actualización automática de `data/reportes.json`.

## 3. Qué se incluyó en v3.2
- **Fecha automática**: `<input type="date">` + **`Cargar fecha`** consulta `data/reportes.json` y **Open-Meteo** (vientos 700/300 hPa y lluvia, con conversión `desde° → hacia°` y respaldo histórico/10 m).
- **Evolución horaria (`00Z–23Z` / CST)** con slider y botón **`▶ Animar viento`**.
- **Badges de origen** (`Medido`, `Referencia`, `Pronóstico`, `Manual`, `Sin dato`) + reporte manual colapsado.
- **Persistencia en `localStorage`**: al recargar se conservan fecha, clima, hora, pines, bloqueos y malla.
- **Física y claridad**: `H_km` mínimo `0.1 km`, etiqueta honesta **`SO₂ (proxy en barrancas)`**, indicador de distancia/% dentro del **radio de 12 km CENAPRED**, pluma con sprite radial suave, caída gravitacional y velocidad calibrada, botón **`Norte ↑`** exacto y malla **`64×64` / `128×128`** en Avanzado GIS.
- **Service Worker (`sw.js`)**: estrategia *network-first* para `.html` y `.json`, sin cachear respuestas de Open-Meteo.
- **Diseño móvil limpio**: tira superior de vistas (`3D Local | 3D Reg. | Mapa 2D`), barra inferior fija (`Mapa | Fecha | Ruta | GIS | Play`) y *bottom sheet* sin encimamientos.

## Estructura
- `index.html` — Aplicación completa.
- `sw.js` — Service Worker `popo-v3-2-pwa-1`.
- `manifest.json`, `icon-192.png`, `icon-512.png` — PWA instalable.
- `data/reportes.json` — Histórico diario indexado por fecha (`YYYY-MM-DD`).
- `scripts/actualizar_reportes.py` — Script diario de actualización (VAAC NOAA).
- `.github/workflows/actualizar_reportes.yml` — Workflow de GitHub Actions (`08:15 CST` diario).
- `iniciar_local.bat` / `iniciar_local.sh` — Arranque local en un clic.
