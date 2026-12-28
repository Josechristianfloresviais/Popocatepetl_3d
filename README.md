# Popocatépetl Live v4.0 (Desktop y Móvil — PWA / GitHub Pages)

Aplicación web interactiva 3D y 2D para simulación educativa de dispersión de **ceniza**, **SO₂**, **lahares** y **rutado óptimo A\* estilo Uber** en el volcán Popocatépetl (`19.0231°N, 98.6228°W`), preparada para **GitHub Pages**, escritorio (Windows/macOS/Linux) e instalación **PWA** en teléfono (iPhone / Android).

> **Aviso de seguridad:** Esta herramienta es un **simulador educativo y exploratorio**. No sustituye los avisos oficiales de **CENAPRED** ni de **Protección Civil**. Ante actividad real, sigue siempre las indicaciones oficiales.

---

## Novedades de v4.0
- **Nuevo ícono oficial personalizado** generado en alta resolución (2048×2048) y adaptado a todos los formatos:
  - `icon-512.png` (512×512 PNG)
  - `icon-192.png` (192×192 PNG)
  - `icon-maskable-512.png` (512×512 adaptativo para Android con zona segura `#141615`)
  - `apple-touch-icon.png` (180×180 oficial para pantalla de inicio en iPhone/iPad)
  - `favicon-32.png` y `favicon.ico` (16/32/48 px para pestaña de navegador y acceso directo en PC)
- **Ícono integrado en la barra superior** (reemplaza el punto naranja por tu ícono en `.brand-pill`).
- **Color de tema `#141615`** alineado exactamente al borde exterior del ícono para una integración limpia en barra de estado y splash screen.
- **Migración automática desde v3.3:** conserva tus ajustes, reportes manuales locales y rutas GPX/KML guardadas al abrir v4.0 por primera vez.
- **Service Worker `popo-v4-0-pwa-1`** con limpieza automática de cachés `v3.x` y verificación de actualización al iniciar.

---

## Estructura del paquete

```text
Popocatepetl_Live_v4_0/
├── index.html                           # App principal 3D/2D (Three.js + DEM + A* + GPX/KML)
├── manifest.json                        # Manifiesto PWA (any + maskable)
├── sw.js                                # Service Worker (caché: popo-v4-0-pwa-1)
├── icon-512.png                         # Ícono PWA 512×512
├── icon-192.png                         # Ícono PWA 192×192
├── icon-maskable-512.png                # Ícono adaptativo Android 512×512
├── apple-touch-icon.png                 # Ícono pantalla de inicio iOS 180×180
├── favicon-32.png                       # Favicon PNG 32×32
├── favicon.ico                          # Favicon multi-tamaño (16/32/48 px)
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

## Uso local rápido
- **Windows:** doble clic en `iniciar_local.bat` (abre `http://localhost:8080/index.html`).
- **Linux / macOS / Git Bash:** ejecuta `./iniciar_local.sh`.

## Despliegue en GitHub Pages
1. Sube **el contenido** de `Popocatepetl_Live_v4_0/` a la raíz de tu repositorio (incluyendo `.github/` y `.nojekyll`).
2. Si actualizas desde v3.3, **no sobrescribas `data/reportes.json`**.
3. En **Settings → Pages**, selecciona la rama principal y carpeta `/ (root)`.
4. En **Settings → Actions → General → Workflow permissions**, habilita **Read and write permissions** para la actualización diaria automática.
