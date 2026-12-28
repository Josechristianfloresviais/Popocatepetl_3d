@echo off
chcp 65001 >nul
title Popocatepetl Live v4.0 — Servidor Local
cd /d "%~dp0"
echo ===================================================
echo   Popocatepetl Live v4.0 (Desktop y Movil)
echo   Iniciando servidor local en http://localhost:8080
echo ===================================================
echo.
echo NOTA: No cierres esta ventana mientras uses la app.
echo Para cerrar el servidor presiona Ctrl + C.
echo.

where python >nul 2>nul
if %errorlevel%==0 (
  start "" http://localhost:8080/index.html
  python -m http.server 8080 --bind 0.0.0.0
  goto :end
)

where py >nul 2>nul
if %errorlevel%==0 (
  start "" http://localhost:8080/index.html
  py -3 -m http.server 8080 --bind 0.0.0.0
  goto :end
)

echo [ERROR] No se encontro Python instalado en PATH.
echo Instala Python 3 o abre este proyecto con Live Server en VS Code / GitHub Pages.
pause
:end
