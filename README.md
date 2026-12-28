# Popocatépetl Live v3.3 (Desktop y Móvil — PWA / GitHub Pages)

Aplicación web interactiva 3D y 2D para simulación educativa de dispersión de **ceniza**, **SO₂**, **lahares** y **rutado óptimo A\* estilo Uber** en el volcán Popocatépetl (`19.0231°N, 98.6228°W`), preparada para **GitHub Pages**, escritorio (Windows/macOS/Linux) e instalación **PWA** en teléfono (iPhone / Android).

> **Aviso de seguridad:** Esta herramienta es un **simulador educativo y exploratorio**. No sustituye los avisos oficiales de **CENAPRED** ni de **Protección Civil**. Ante actividad real, sigue siempre las indicaciones oficiales.

---

## Estructura del paquete

```text
Popocatépetl_Live_v3_3/
├── index.html                           # App principal 3D/2D (Three.js + DEM + A* + GPX/KML)
├── manifest.json                        # Manifiesto PWA instalable
├── sw.js                                # Service Worker (caché: popo-v3-3-pwa-1)
├── icon-192.png                         # Ícono PWA 192×192
├── icon-512.png                         # Ícono PWA 512×512
├── .nojekyll                            # Evita filtrado de Jekyll en GitHub Pages
├── data/
│   └── reportes.json                    # Historial diario (NO sobrescribir al actualizar)
├── scripts/
│   └── actualizar_reportes.py           # Automatización diaria (Open-Meteo + NOAA VAAC)
├── .github/workflows/
│   └── actualizar_reportes.yml          # GitHub Action diaria (2 veces/día + manual)
├── iniciar_local.bat                    # Lanzador local para Windows
├── iniciar_local.sh                     # Lanzador local para Linux/macOS/Git Bash
├── LEEME_QUE_BORRAR_Y_METER.md          # Guía de actualización sin perder historial
└── README.md                            # Este archivo
```

---

## Despliegue rápido en GitHub Pages

1. Crea un repositorio en GitHub (por ejemplo `popocatepetl-live`).
2. Sube **el contenido** de la carpeta `Popocatépetl_Live_v3_3/` a la raíz del repositorio (incluida la carpeta `.github/` y el archivo `.nojekyll`).
3. Ve a **Settings → Pages**:
   - Source: **Deploy from a branch**
   - Branch: `main` / `/ (root)` → **Save**.
4. Ve a **Settings → Actions → General → Workflow permissions**:
   - Selecciona **Read and write permissions** → **Save** (necesario para que el bot actualice `data/reportes.json`).
5. Ve a la pestaña **Actions**, selecciona **Actualizar reportes diarios Popocatépetl** y pulsa **Run workflow** para traer el primer reporte real de viento y avisos.

---

## Prueba local en Windows

Haz doble clic en `iniciar_local.bat` (usa `python -m http.server 8080`). No abras `index.html` con doble clic directo (`file://`), ya que los Service Workers y la carga de `data/reportes.json` requieren `http://localhost` o `https://`.

### Instalar como app en iPhone (Safari)
1. Abre la URL de tu sitio en **GitHub Pages** desde Safari.
2. Toca **Compartir → Agregar a pantalla de inicio**.
3. Abre **Popo Live 3.3** desde el ícono para usarla a pantalla completa.

---

## Modelos y fuentes científicas incluidas

- **Tasa de emisión (MER):** Mastin et al. (2009) — `H = 2.0 · V̇^0.241`.
- **Perfil vertical de inyección:** Suzuki (1983).
- **Velocidad terminal de partículas:** Ganser (1993) para 4 granulometrías (63 µm a 4 mm).
- **Dispersión atmosférica:** Clases de estabilidad Pasquill–Gifford (A–F).
- **Lahares:** Índice de concavidad topográfica (Laplaciano del DEM) + pendiente + lluvia (`mm/h`) + descenso desde la cota alta (>3,700 m).
- **Relieve real:** Tiles AWS Terrarium PNG (`z=10–13`) con respaldo analítico offline instantáneo.
- **Capas base:** Esri World Imagery HD, Google Satélite, Google Híbrido, OpenTopoMap y Relieve Offline.
- **Meteorología en vivo:** Open-Meteo (`500 hPa` ≈ cota del cráter + precipitación).
- **Importador Wikiloc:** Archivos `.GPX` y `.KML` trazados en **amarillo** de alto contraste sobre el relieve 3D.
- **Rutas A\*:** Motor 8-direccional ponderado con función de caminata de Tobler, bloqueo manual de zonas, comparación rápida vs. segura y exportación `.GPX` / `.KML`.
