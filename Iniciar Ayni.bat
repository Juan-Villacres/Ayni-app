@echo off
cd /d "%~dp0"
echo Iniciando Ayni en http://localhost:8000 ...
start "" http://localhost:8000
py -m ayni
pause
