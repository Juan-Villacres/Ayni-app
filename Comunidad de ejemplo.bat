@echo off
cd /d "%~dp0"
echo Creando la comunidad de ejemplo (contrasena: ayni123) ...
py scripts\seed_demo.py
pause
