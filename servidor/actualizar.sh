#!/usr/bin/env bash
# =====================================================================
#  Ayni · actualizar el código en el servidor (sin tocar datos ni modelos)
#  Uso, como root:   bash ayni/servidor/actualizar.sh
#  Conserva: la base de datos, las fotos, correo.ini, las llaves, los
#  modelos y las librerías de Python.  Solo cambia el código y reinicia.
# =====================================================================
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)"
APP=/opt/ayni
[ "$(id -u)" = 0 ] || { echo "Ejecútalo como root."; exit 1; }
[ -d "$APP/venv" ] || { echo "Ayni no está instalado aquí; usa servidor/instalar.sh"; exit 1; }

echo "==> Copia de seguridad antes de actualizar"
/usr/local/bin/ayni-respaldo || true

echo "==> Actualizando el código"
rsync -a --delete \
  --exclude 'modelos/' --exclude 'venv/' \
  --exclude 'ayni.db*' --exclude 'media/' --exclude 'correo.ini' --exclude 'vapid.json' \
  --exclude '__pycache__/' --exclude '.pytest_cache/' \
  "$SRC"/ "$APP"/
chown -R root:root "$APP"
chmod -R u=rwX,go=rX "$APP"
# por si cambian las librerías que necesita Ayni (rápido si no hay nada nuevo)
"$APP/venv/bin/pip" install -q -r "$APP/requirements.txt" || true

echo "==> Reiniciando Ayni (tarda unos 40 segundos en cargar los modelos)"
systemctl restart ayni
sleep 40
if systemctl is-active --quiet ayni; then
  printf '\n\033[1;32m✔ Ayni actualizada a la versión %s y funcionando.\033[0m\n' \
    "$(grep -oP '__version__ = "\K[^"]+' "$APP/ayni/__init__.py")"
else
  echo "Algo falló al reiniciar Ayni. Mira el detalle con:  journalctl -u ayni -n 50"
fi
