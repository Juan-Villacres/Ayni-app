#!/usr/bin/env bash
# =====================================================================
#  Ayni · instalación en un servidor Ubuntu 24.04 (Contabo u otro)
#  Uso, como root, dentro de la carpeta subida:
#      bash servidor/instalar.sh ayniapp.org
#  Deja Ayni funcionando en https://<dominio> con:
#   - Caddy: https gratis y automático (certificados Let's Encrypt)
#   - Ayni como servicio del sistema (arranca solo si el servidor se reinicia)
#   - cortafuegos (solo SSH, http y https) y copia de seguridad diaria
#  Se puede volver a ejecutar sin problema (por ejemplo, para actualizar).
# =====================================================================
set -euo pipefail
DOM="${1:-ayniapp.org}"
SRC="$(cd "$(dirname "$0")/.." && pwd)"     # la carpeta de Ayni que subiste
APP=/opt/ayni                                 # el código
DATA=/var/lib/ayni                            # base de datos, fotos, correo.ini, llaves
paso() { printf '\n\033[1;33m==> %s\033[0m\n' "$*"; }

[ "$(id -u)" = 0 ] || { echo "Ejecútalo como root."; exit 1; }

paso "1/9 Actualizando Ubuntu (puede tardar unos minutos)"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get -y -q upgrade
apt-get -y -q install python3 python3-venv python3-pip sqlite3 ufw curl rsync \
        debian-keyring debian-archive-keyring apt-transport-https gnupg

paso "2/9 Memoria de intercambio (swap) de 2 GB, por si acaso"
if ! swapon --show | grep -q /swapfile; then
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q /swapfile /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

paso "3/9 Cortafuegos: solo SSH (22), http (80) y https (443)"
ufw allow OpenSSH >/dev/null
ufw allow 80/tcp  >/dev/null
ufw allow 443/tcp >/dev/null
ufw --force enable

paso "4/9 Usuario del sistema 'ayni' y carpetas"
id ayni >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin ayni
mkdir -p "$APP" "$DATA" /var/backups/ayni
KEEP_RR=()
[ -f "$SRC/modelos/reranker/model.safetensors" ] || KEEP_RR=(--exclude 'modelos/reranker/')   # se descarga en el paso 6
rsync -a --delete "${KEEP_RR[@]}" \
  --exclude 'ayni.db*' --exclude 'media/' --exclude 'correo.ini' --exclude 'vapid.json' \
  --exclude '__pycache__/' --exclude '.pytest_cache/' --exclude 'venv/' \
  "$SRC"/ "$APP"/
# correo.ini (plan B de Gmail): se guarda con los datos, solo legible por Ayni
if [ -f "$SRC/correo.ini" ]; then
  install -m 600 -o ayni -g ayni "$SRC/correo.ini" "$DATA/correo.ini"
fi
chown -R ayni:ayni "$DATA"

paso "5/9 Python y librerías (la parte de inteligencia artificial tarda un poco)"
[ -d "$APP/venv" ] || python3 -m venv "$APP/venv"
"$APP/venv/bin/pip" install -q --upgrade pip
"$APP/venv/bin/pip" install -q torch --index-url https://download.pytorch.org/whl/cpu
"$APP/venv/bin/pip" install -q -r "$APP/requirements.txt" -r "$APP/requirements-ia.txt" \
                              -r "$APP/requirements-fotos.txt" huggingface_hub
"$APP/venv/bin/pip" install -q --no-deps nudenet || true

paso "6/9 Modelos de Ayni"
if [ ! -f "$APP/modelos/minilm-ayni/model.safetensors" ]; then
  echo "AVISO: no está modelos/minilm-ayni (el modelo afinado para Ayni). Súbelo y vuelve a ejecutar."
fi
RR="$APP/modelos/reranker/model.safetensors"
if [ ! -f "$RR" ] || [ "$(stat -c%s "$RR")" != "2271071852" ]; then
  echo "Descargando el reranker (BAAI/bge-reranker-v2-m3, ~2,3 GB, gratis) desde Hugging Face..."
  mkdir -p "$APP/modelos/reranker"
  "$APP/venv/bin/python" - <<PY
from huggingface_hub import snapshot_download
snapshot_download("BAAI/bge-reranker-v2-m3", local_dir="$APP/modelos/reranker",
                  allow_patterns=["*.json", "*.safetensors", "*.model"])
PY
  if [ "$(stat -c%s "$RR")" != "2271071852" ]; then
    echo "AVISO: el reranker descargado no tiene el tamaño esperado; Ayni funcionará, pero revísalo."
  fi
fi
chown -R root:root "$APP"
chmod -R u=rwX,go=rX "$APP"     # el usuario 'ayni' puede leer y ejecutar, no modificar

paso "7/9 Servicio de Ayni"
ENVF=/etc/ayni.env
if [ ! -f "$ENVF" ]; then
  umask 077
  cat > "$ENVF" <<ENV
AYNI_DATABASE=$DATA/ayni.db
AYNI_SECRET_KEY=$(python3 -c 'import secrets; print(secrets.token_urlsafe(48))')
AYNI_PROXY=1
AYNI_DEMO=0
AYNI_PUSH_CONTACT=mailto:ayni.v0.app@gmail.com
PORT=8000
ENV
fi
cat > /etc/systemd/system/ayni.service <<UNIT
[Unit]
Description=Ayni, trueque en círculo
After=network-online.target
Wants=network-online.target

[Service]
User=ayni
Group=ayni
WorkingDirectory=$DATA
EnvironmentFile=$ENVF
ExecStart=$APP/venv/bin/python -m ayni --host 127.0.0.1 --port 8000
Environment=PYTHONPATH=$APP
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload
systemctl enable ayni >/dev/null
systemctl restart ayni

paso "8/9 Caddy: https automático para $DOM"
if ! command -v caddy >/dev/null; then
  rm -f /etc/apt/sources.list.d/caddy-stable.list
  apt-get -y -q install caddy || {
  # si Ubuntu no lo trae, desde el repositorio oficial de Caddy
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
  curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' > /etc/apt/sources.list.d/caddy-stable.list
  apt-get update -q && apt-get -y -q install caddy; }
fi
mkdir -p /etc/caddy
cat > /etc/caddy/Caddyfile <<CADDY
$DOM {
	encode gzip
	request_body {
		max_size 25MB
	}
	reverse_proxy 127.0.0.1:8000
}
www.$DOM {
	redir https://$DOM{uri} permanent
}
CADDY
systemctl reload caddy || systemctl restart caddy

paso "9/9 Copia de seguridad diaria (se guardan las últimas 14)"
cat > /usr/local/bin/ayni-respaldo <<'SH'
#!/bin/sh
set -e
D=$(date +%F)
sqlite3 /var/lib/ayni/ayni.db ".backup '/var/backups/ayni/ayni-$D.db'"
tar czf "/var/backups/ayni/fotos-$D.tgz" -C /var/lib/ayni media 2>/dev/null || true
find /var/backups/ayni -type f -mtime +14 -delete
SH
chmod +x /usr/local/bin/ayni-respaldo
echo "30 3 * * * root /usr/local/bin/ayni-respaldo" > /etc/cron.d/ayni-respaldo

sleep 5
if systemctl is-active --quiet ayni; then
  printf '\n\033[1;32m✔ Ayni está funcionando.\033[0m  Abre https://%s\n' "$DOM"
  echo "  (Si el dominio aún no apunta a este servidor, el https se activará solo cuando apunte.)"
  echo "  La primera persona que se registre será la administradora: regístrate tú primero."
else
  echo "Algo falló al iniciar Ayni. Mira el detalle con:  journalctl -u ayni -n 50"
fi
