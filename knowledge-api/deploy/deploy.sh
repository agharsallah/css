#!/usr/bin/env bash
# Deploy knowledge-api to the VPS: the code of this checkout (knowledge-api/ + config/), its locked Python env,
# the systemd unit and the nginx site with a Let's Encrypt certificate. Idempotent: run it again to redeploy.
#
#   knowledge-api/deploy/deploy.sh                 # deploy / redeploy (from anywhere in the css repo)
#   knowledge-api/deploy/deploy.sh --rotate-key    # same, with a new KNOWLEDGE_API_KEY (hand it to the team)
#   knowledge-api/deploy/deploy.sh --check         # only the checks (health, 401 without key, search with key)
#
# Needs: SSH as root to the VPS (the key for `make tunnel`), rsync. Never prints the API key.
# Server layout: code /srv/knowledge-api/app (root-owned, read-only to the service; installed editable so the
# package finds config/ next to src/), venv /srv/knowledge-api/venv, model cache /srv/knowledge-api/models,
# settings + key /etc/knowledge-api/knowledge-api.env (root:knowledgeapi 640).
set -euo pipefail

VPS_HOST=${VPS_HOST:-root@38.242.217.131}
VPS_PORT=${VPS_PORT:-3333}
DOMAIN=${KNOWLEDGE_DOMAIN:-knowledge.38-242-217-131.sslip.io}
PYTHON=${KNOWLEDGE_PYTHON:-/opt/uv-python/cpython-3.14.6-linux-x86_64-gnu/bin/python3.14}  # from the data_platform role
ROTATE=0
CHECK_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --rotate-key) ROTATE=1 ;;
    --check) CHECK_ONLY=1 ;;
    -h|--help) sed -n '2,12p' "$0"; exit 0 ;;
    *) echo "unknown argument: $arg" >&2; exit 2 ;;
  esac
done

REPO=$(cd "$(dirname "$0")/../.." && pwd)
SSH=(ssh -p "$VPS_PORT" -o BatchMode=yes -o ConnectTimeout=15 "$VPS_HOST")

check() {
  echo "== checks"
  "${SSH[@]}" "curl -fsS -m 10 http://127.0.0.1:8030/health; echo" && echo "   server: 127.0.0.1:8030/health ok"
  local code
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 15 "https://$DOMAIN/health")
  echo "   https://$DOMAIN/health -> $code (expect 200)"
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 15 -H 'content-type: application/json' \
         -d '{"query":"Franchise","top_k":1}' "https://$DOMAIN/v1/search")
  echo "   POST /v1/search without key -> $code (expect 401)"
  code=$(curl -s -o /dev/null -w '%{http_code}' -m 15 -H 'X-API-Key: wrong' -H 'content-type: application/json' \
         -d '{"query":"Franchise","top_k":1}' "https://$DOMAIN/v1/search")
  echo "   POST /v1/search with a wrong key -> $code (expect 401)"
  # the right key is read on the server and used there against the public URL: it never crosses this terminal
  "${SSH[@]}" "set -e; . /etc/knowledge-api/knowledge-api.env; curl -s -o /dev/null -w '   POST /v1/search with the key -> %{http_code} (expect 200)\n' -m 30 \
     -H \"X-API-Key: \$KNOWLEDGE_API_KEY\" -H 'content-type: application/json' \
     -d '{\"query\":\"Franchise wechseln\",\"lang\":\"de\",\"top_k\":2}' https://$DOMAIN/v1/search"
}

if [ "$CHECK_ONLY" = 1 ]; then check; exit 0; fi

echo "== prepare the server"
"${SSH[@]}" "id knowledgeapi >/dev/null 2>&1 || useradd --system --home-dir /srv/knowledge-api/home --create-home --shell /usr/sbin/nologin knowledgeapi
install -d -o root -g root -m 0755 /srv/knowledge-api /srv/knowledge-api/app /srv/knowledge-api/venv /etc/knowledge-api
install -d -o knowledgeapi -g knowledgeapi -m 0750 /srv/knowledge-api/home /srv/knowledge-api/models"

echo "== upload the code ($(git -C "$REPO" rev-parse --short HEAD 2>/dev/null || echo '?'))"
EXCLUDES=(--exclude=.venv/ --exclude='.env*' --exclude=.cache/ --exclude=__pycache__/ --exclude=.pytest_cache/
          --exclude=.ruff_cache/ --exclude=.DS_Store --exclude='*.log' --exclude=tests/ --exclude=eval/results/)
for dir in knowledge-api config; do
  rsync -rlptD --delete --checksum "${EXCLUDES[@]}" -e "ssh -p $VPS_PORT" \
    "$REPO/$dir/" "$VPS_HOST:/srv/knowledge-api/app/$dir/"
done

echo "== install (uv sync --frozen, unit, nginx, certificate)"
"${SSH[@]}" "DOMAIN='$DOMAIN' PYTHON='$PYTHON' ROTATE='$ROTATE' bash -s" <<'REMOTE'
set -euo pipefail
APP=/srv/knowledge-api/app/knowledge-api
ENVF=/etc/knowledge-api/knowledge-api.env

# settings + key: written once; the key is regenerated only with --rotate-key
if [ ! -f "$ENVF" ] || [ "$ROTATE" = 1 ]; then
  key=$(openssl rand -hex 32)
  if [ -f "$ENVF" ]; then
    sed -i "s/^KNOWLEDGE_API_KEY=.*/KNOWLEDGE_API_KEY=$key/" "$ENVF"
    echo "   new KNOWLEDGE_API_KEY written to $ENVF"
  else
    sed "s/^KNOWLEDGE_API_KEY=.*/KNOWLEDGE_API_KEY=$key/" "$APP/deploy/knowledge-api.env.example" > "$ENVF"
    echo "   $ENVF created with a new KNOWLEDGE_API_KEY"
  fi
  unset key
fi
chown root:knowledgeapi "$ENVF"; chmod 0640 "$ENVF"

cd "$APP"
UV_PROJECT_ENVIRONMENT=/srv/knowledge-api/venv UV_CACHE_DIR=/var/cache/uv UV_PYTHON_DOWNLOADS=never \
  /usr/local/bin/uv sync --frozen --no-dev --compile-bytecode --python "$PYTHON" \
  --reinstall-package knowledge-api --reinstall-package css-config --quiet

install -m 0644 "$APP/deploy/knowledge-api.service" /etc/systemd/system/knowledge-api.service
systemctl daemon-reload
systemctl enable --quiet knowledge-api
systemctl restart knowledge-api

SITE=/etc/nginx/sites-available/knowledge-api
if [ ! -f /etc/letsencrypt/live/knowledge-api/fullchain.pem ]; then
  sed "s/__DOMAIN__/$DOMAIN/g" "$APP/deploy/nginx-knowledge-api-acme.conf" > "$SITE"
  ln -sfn "$SITE" /etc/nginx/sites-enabled/knowledge-api
  nginx -t -q && systemctl reload nginx
  certbot certonly --webroot -w /var/www/letsencrypt --cert-name knowledge-api --non-interactive --agree-tos \
    --register-unsafely-without-email --deploy-hook "systemctl reload nginx" -d "$DOMAIN"
fi
sed "s/__DOMAIN__/$DOMAIN/g" "$APP/deploy/nginx-knowledge-api.conf" > "$SITE"
ln -sfn "$SITE" /etc/nginx/sites-enabled/knowledge-api
nginx -t -q && systemctl reload nginx

# the first start downloads the e5 model (~560 MB) into /srv/knowledge-api/models
for i in $(seq 1 150); do
  curl -fsS -m 5 http://127.0.0.1:8030/health >/dev/null 2>&1 && { echo "   up after ${i}x2 s"; break; }
  sleep 2
done
systemctl is-active knowledge-api
REMOTE

check
