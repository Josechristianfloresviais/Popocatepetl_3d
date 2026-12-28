@echo off
title Popocatepetl Live v3.2 - Servidor Local
cd /d "%~dp0"
echo Iniciando servidor local en http://localhost:8000 ...
echo Cierra esta ventana cuando termines de usar la app.
start "" "http://localhost:8000"
where py >nul 2>nul
if %errorlevel%==0 (
  py -m http.server 8000
) else (
  python -m http.server 8000
)
pause
