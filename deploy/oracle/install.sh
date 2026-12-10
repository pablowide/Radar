#!/usr/bin/env bash
# WIDE RADAR - instalación en un servidor Ubuntu 22.04/24.04 (pensado para Oracle Cloud Always Free, ARM).
#
#   git clone https://github.com/pablowide/Radar.git && cd Radar
#   sudo bash deploy/oracle/install.sh --domain radar.widecreative.ai
#
# Opciones:
#   --domain NOMBRE     dominio público (obligatorio). Sin DNS propio: IP-con-guiones.sslip.io (ej. 129-80-1-2.sslip.io)
#   --no-ollama         no instala la IA local (la app usa reglas)
#   --no-searxng        no instala el buscador local
#   --admin EMAIL       crea el administrador al final (pide la contraseña)
#   --prebuilt-ui       usa frontend/dist ya compilado en la copia local (no instala Node ni compila)
#
# Es idempotente: se puede volver a correr para actualizar. No toca el .env si ya existe.
set -euo pipefail

DOMAIN=""; WITH_OLLAMA=1; WITH_SEARXNG=1; ADMIN=""; PREBUILT=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --domain) DOMAIN="$2"; shift 2;;
    --no-ollama) WITH_OLLAMA=0; shift;;
    --no-searxng) WITH_SEARXNG=0; shift;;
    --admin) ADMIN="$2"; shift 2;;
    --prebuilt-ui) PREBUILT=1; shift;;
    *) echo "Opción desconocida: $1"; exit 1;;
  esac
done
[[ $EUID -eq 0 ]] || { echo "Ejecutalo con sudo"; exit 1; }
[[ -n "$DOMAIN" ]] || { echo "Falta --domain (ej. radar.widecreative.ai o 129-80-1-2.sslip.io)"; exit 1; }

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
APP=/opt/wideradar
SVC_USER=wideradar
HAS_SYSTEMD=0; [[ -d /run/systemd/system ]] && HAS_SYSTEMD=1
step() { echo -e "\n\033[1;36m==> $*\033[0m"; }

step "Paquetes del sistema"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -y -q python3 python3-venv python3-dev build-essential git rsync curl sqlite3 caddy \
  libxml2-dev libxslt1-dev zlib1g-dev
# Node 18+ para compilar la interfaz (el de Ubuntu 24.04 alcanza; en 22.04 se usa NodeSource)
if [[ $PREBUILT == 0 ]] && ! command -v node >/dev/null || [[ "$(node -v | sed 's/v\([0-9]*\).*/\1/')" -lt 18 ]]; then
  if apt-cache policy nodejs | grep -q "Candidate: 1[89]\|Candidate: 2[0-9]"; then
    apt-get install -y -q nodejs npm
  else
    curl -fsSL https://deb.nodesource.com/setup_20.x | bash -
    apt-get install -y -q nodejs
  fi
fi

step "Usuario de servicio y código en $APP"
id -u "$SVC_USER" >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/wideradar --shell /usr/sbin/nologin "$SVC_USER"
mkdir -p "$APP"
DIST_EXCL="--exclude frontend/dist"; [[ $PREBUILT == 1 ]] && DIST_EXCL=""
[[ $PREBUILT == 1 && ! -f "$SRC/frontend/dist/index.html" ]] && { echo "--prebuilt-ui: falta $SRC/frontend/dist"; exit 1; }
rsync -a --delete --exclude .git --exclude .venv --exclude node_modules $DIST_EXCL \
  --exclude data --exclude backups --exclude logs --exclude .env "$SRC/" "$APP/"
mkdir -p "$APP/data" "$APP/backups" "$APP/logs"
chown -R "$SVC_USER:$SVC_USER" "$APP"

step "Dependencias Python"
sudo -u "$SVC_USER" bash -c "cd $APP && python3 -m venv .venv && .venv/bin/pip install -q --upgrade pip && .venv/bin/pip install -q -r requirements.txt"

if [[ $PREBUILT == 0 ]]; then
  step "Interfaz web"
  sudo -u "$SVC_USER" bash -c "cd $APP/frontend && HOME=/var/lib/wideradar npm ci --no-audit --no-fund --loglevel=error && npm run build --silent"
fi

step "Configuración (.env)"
if [[ ! -f "$APP/.env" ]]; then
  cat > "$APP/.env" <<ENV
# Generado por deploy/oracle/install.sh. Editar con: sudo nano $APP/.env  y luego: sudo systemctl restart wideradar
WR_HOST=127.0.0.1
WR_PORT=8765
WR_PUBLIC_MODE=true
WR_PUBLIC_URL=https://$DOMAIN
WR_FORWARDED_ALLOW_IPS=127.0.0.1
WR_SESSION_HOURS=12
WR_SCHEDULER_ENABLED=true

# Registro: solo emails de estos dominios (separados por coma)
WR_REGISTRATION_ENABLED=true
WR_ALLOWED_EMAIL_DOMAINS=widecreative.ai

# Email para confirmar cuentas y recuperar contraseñas (Google Workspace: smtp.gmail.com + contraseña de aplicación).
# Si queda vacío, cada registro nuevo espera la aprobación de un administrador en Configuración > Usuarios.
WR_SMTP_HOST=
WR_SMTP_PORT=587
WR_SMTP_USER=
WR_SMTP_PASSWORD=
WR_SMTP_FROM=

WR_OLLAMA_URL=http://127.0.0.1:11434
WR_OLLAMA_MODEL=qwen3:4b
WR_OLLAMA_ENABLED=$([[ $WITH_OLLAMA == 1 ]] && echo true || echo false)
WR_SEARXNG_URL=http://127.0.0.1:8888

# Opcionales gratuitos
WR_INEGI_DENUE_TOKEN=
WR_MERCADOPUBLICO_TICKET=
WR_HUNTER_API_KEY=
WR_HUNTER_MONTHLY_BUDGET=50
ENV
  chown "$SVC_USER:$SVC_USER" "$APP/.env"; chmod 600 "$APP/.env"
else
  sed -i "s|^WR_PUBLIC_URL=.*|WR_PUBLIC_URL=https://$DOMAIN|" "$APP/.env"
  echo ".env existente conservado (solo se actualizó WR_PUBLIC_URL)"
fi

step "Base de datos (migraciones)"
sudo -u "$SVC_USER" bash -c "cd $APP && PYTHONPATH=$APP .venv/bin/python -c 'from backend.main import init_db; init_db()'"

if [[ $WITH_SEARXNG == 1 ]]; then
  step "SearXNG local (127.0.0.1:8888)"
  id -u searxng >/dev/null 2>&1 || useradd --system --create-home --home-dir /var/lib/searxng --shell /usr/sbin/nologin searxng
  if [[ ! -d /opt/searxng/.git ]]; then git clone -q --depth 1 https://github.com/searxng/searxng.git /opt/searxng; else git -C /opt/searxng pull -q; fi
  chown -R searxng:searxng /opt/searxng
  sudo -u searxng bash -c "cd /opt/searxng && python3 -m venv .venv && .venv/bin/pip install -q -U pip setuptools wheel pyyaml msgspec typing_extensions && .venv/bin/pip install -q --use-pep517 --no-build-isolation -e ."
  mkdir -p /etc/searxng
  if [[ ! -f /etc/searxng/settings.yml ]]; then
    cat > /etc/searxng/settings.yml <<YML
use_default_settings: true
general:
  instance_name: "Wide Radar search"
server:
  bind_address: "127.0.0.1"
  port: 8888
  secret_key: "$(openssl rand -hex 32)"
  limiter: false
  public_instance: false
  image_proxy: false
search:
  formats: [html, json]
  safe_search: 0
YML
    chown searxng:searxng /etc/searxng/settings.yml; chmod 640 /etc/searxng/settings.yml
  fi
fi

if [[ $WITH_OLLAMA == 1 ]]; then
  step "Ollama (IA local, 127.0.0.1:11434)"
  command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
fi

step "Servicios"
cat > /etc/systemd/system/wideradar.service <<UNIT
[Unit]
Description=Wide Radar
After=network-online.target
Wants=network-online.target

[Service]
User=$SVC_USER
Group=$SVC_USER
WorkingDirectory=$APP
Environment=PYTHONPATH=$APP
ExecStart=$APP/.venv/bin/python -m backend.main
Restart=always
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$APP/data $APP/backups $APP/logs

[Install]
WantedBy=multi-user.target
UNIT
if [[ $WITH_SEARXNG == 1 ]]; then
cat > /etc/systemd/system/searxng.service <<UNIT
[Unit]
Description=SearXNG local para Wide Radar
After=network-online.target

[Service]
User=searxng
Group=searxng
WorkingDirectory=/opt/searxng
Environment=SEARXNG_SETTINGS_PATH=/etc/searxng/settings.yml
ExecStart=/opt/searxng/.venv/bin/python searx/webapp.py
Restart=always
RestartSec=5
NoNewPrivileges=true

[Install]
WantedBy=multi-user.target
UNIT
fi
cat > /etc/caddy/Caddyfile <<CADDY
$DOMAIN {
	encode zstd gzip
	reverse_proxy 127.0.0.1:8765
	header -Server
	log {
		output file /var/log/caddy/wideradar.log
	}
}
CADDY
mkdir -p /var/log/caddy && chown caddy:caddy /var/log/caddy 2>/dev/null || true
caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile >/dev/null

step "Firewall del sistema (puertos 80 y 443)"
# Las imágenes Ubuntu de Oracle traen reglas iptables que bloquean todo salvo SSH.
for p in 80 443; do
  iptables -C INPUT -p tcp --dport $p -m state --state NEW -j ACCEPT 2>/dev/null || \
    iptables -I INPUT 5 -p tcp --dport $p -m state --state NEW -j ACCEPT 2>/dev/null || true
done
command -v netfilter-persistent >/dev/null && netfilter-persistent save >/dev/null 2>&1 || true
command -v ufw >/dev/null && ufw status | grep -q "Status: active" && { ufw allow 80/tcp; ufw allow 443/tcp; } || true

if [[ $HAS_SYSTEMD == 1 ]]; then
  systemctl daemon-reload
  systemctl enable --now wideradar
  systemctl restart wideradar
  [[ $WITH_SEARXNG == 1 ]] && systemctl enable --now searxng && systemctl restart searxng
  systemctl enable caddy && systemctl reload-or-restart caddy
  if [[ $WITH_OLLAMA == 1 ]]; then
    systemctl enable --now ollama 2>/dev/null || true
    sleep 3; ollama pull "$(grep '^WR_OLLAMA_MODEL=' $APP/.env | cut -d= -f2)" || echo "No se pudo descargar el modelo ahora; reintentá con: ollama pull qwen3:4b"
  fi
else
  echo "Sin systemd en este entorno: se escribieron las unidades pero no se iniciaron."
fi

if [[ -n "$ADMIN" ]]; then
  step "Administrador"
  sudo -u "$SVC_USER" bash -c "cd $APP && PYTHONPATH=$APP .venv/bin/python -m backend.cli create-admin $ADMIN" </dev/tty
fi

step "Listo"
cat <<MSG
Wide Radar: https://$DOMAIN
- Crear o resetear un administrador:  sudo -u $SVC_USER bash -c 'cd $APP && PYTHONPATH=$APP .venv/bin/python -m backend.cli create-admin tu@widecreative.ai'
- Configurar el email (SMTP):         sudo nano $APP/.env  &&  sudo systemctl restart wideradar
- Ver logs:                           journalctl -u wideradar -f
- Actualizar a una versión nueva:     cd $SRC && git pull && sudo bash deploy/oracle/install.sh --domain $DOMAIN
Recordá abrir los puertos 80 y 443 en la Security List de la VCN (consola de Oracle).
MSG
