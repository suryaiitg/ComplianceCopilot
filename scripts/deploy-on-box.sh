#!/usr/bin/env bash
# Run ON the EC2 instance from the ComplianceCopilot repo root.
set -euo pipefail

DOMAIN="cc.networktopology.online"
SKIP_CERTBOT=0
SKIP_NGINX=0
SKIP_BUILD=0

usage() {
  cat <<'EOF'
Usage: ./scripts/deploy-on-box.sh [options]

Options:
  --domain NAME       Public hostname (default: cc.networktopology.online)
  --skip-certbot      Skip certbot (nginx HTTP only)
  --skip-nginx        Skip nginx install/reload
  --skip-build        Skip docker compose build (up -d only)
  -h, --help          Show this help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --domain) DOMAIN="$2"; shift 2 ;;
    --skip-certbot) SKIP_CERTBOT=1; shift ;;
    --skip-nginx) SKIP_NGINX=1; shift ;;
    --skip-build) SKIP_BUILD=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 1 ;;
  esac
done

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "==> Compliance Copilot deploy (domain: ${DOMAIN})"

# ---- swap (t2.medium has ~3.8 GiB RAM; Vite build needs headroom) ----
if [[ "$(swapon --show | wc -l)" -eq 0 ]]; then
  echo "==> No swap detected — creating 4G /swapfile"
  if [[ ! -f /swapfile ]]; then
    sudo fallocate -l 4G /swapfile
    sudo chmod 600 /swapfile
    sudo mkswap /swapfile
  fi
  sudo swapon /swapfile
  if ! grep -q '^/swapfile' /etc/fstab 2>/dev/null; then
    echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab >/dev/null
  fi
  echo "    swap enabled: $(free -h | awk '/Swap/{print $2}')"
else
  echo "==> Swap already active"
fi

# ---- env checks ----
if [[ ! -f backend/.env ]]; then
  echo "ERROR: backend/.env missing. Copy backend/.env.example and fill AWS + Cognito." >&2
  exit 1
fi

if [[ ! -f frontend/.env.production ]]; then
  if [[ -f frontend/.env.production.ec2.example ]]; then
    echo "==> frontend/.env.production missing — copying from ec2 example"
    cp frontend/.env.production.ec2.example frontend/.env.production
  else
    echo "ERROR: frontend/.env.production missing." >&2
    exit 1
  fi
fi

if [[ ! -f .env ]]; then
  if [[ -f .env.compose.example ]]; then
    echo "==> Root .env missing — copying .env.compose.example (set POSTGRES_PASSWORD!)"
    cp .env.compose.example .env
  fi
fi

if grep -q 'change-me-strong-password' .env 2>/dev/null; then
  echo "WARNING: POSTGRES_PASSWORD is still the example value — change .env before prod." >&2
fi

if grep -q 'localhost:8090' frontend/.env.production; then
  echo "WARNING: frontend/.env.production still has localhost redirect URI." >&2
  echo "         For EC2, use https://${DOMAIN}/ in VITE_COGNITO_REDIRECT_URI" >&2
fi

# ---- docker ----
COMPOSE="docker compose -f docker-compose.yml -f docker-compose.prod.yml"

if [[ "$SKIP_BUILD" -eq 1 ]]; then
  echo "==> Starting containers (no build)"
  $COMPOSE up -d
else
  echo "==> Building and starting containers (this may take several minutes)"
  # Serial build reduces peak RAM on small instances.
  $COMPOSE build --parallel 1
  $COMPOSE up -d
fi

echo "==> Waiting for API health"
for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8090/api/healthz >/dev/null 2>&1; then
    echo "    API healthy"
    break
  fi
  if [[ "$i" -eq 30 ]]; then
    echo "ERROR: API did not become healthy. Check: docker logs compliance-copilot-api-1" >&2
    exit 1
  fi
  sleep 2
done

$COMPOSE ps

# ---- nginx ----
if [[ "$SKIP_NGINX" -eq 0 ]]; then
  echo "==> Installing host nginx vhost"
  sudo cp infra/nginx/host-cc.conf /etc/nginx/sites-available/cc
  sudo ln -sf /etc/nginx/sites-available/cc /etc/nginx/sites-enabled/cc
  # Ensure server_name matches deploy domain.
  sudo sed -i "s/server_name cc.networktopology.online;/server_name ${DOMAIN};/" /etc/nginx/sites-available/cc
  sudo nginx -t
  sudo systemctl reload nginx
  echo "    nginx reloaded"
fi

# ---- TLS ----
if [[ "$SKIP_CERTBOT" -eq 0 ]]; then
  if command -v certbot >/dev/null 2>&1; then
    echo "==> Running certbot for ${DOMAIN}"
    if dig +short "$DOMAIN" | grep -q .; then
      CERTBOT_ARGS=(--nginx -d "$DOMAIN" --non-interactive --agree-tos)
      if [[ -n "${CERTBOT_EMAIL:-}" ]]; then
        CERTBOT_ARGS+=(-m "$CERTBOT_EMAIL")
      else
        CERTBOT_ARGS+=(--register-unsafely-without-email)
      fi
      sudo certbot "${CERTBOT_ARGS[@]}" || {
        echo "WARNING: certbot failed — run manually when DNS is ready:" >&2
        echo "  sudo certbot --nginx -d ${DOMAIN}" >&2
      }
    else
      echo "WARNING: DNS for ${DOMAIN} does not resolve — skipping certbot" >&2
    fi
  else
    echo "WARNING: certbot not installed. Run: sudo apt install -y certbot python3-certbot-nginx" >&2
  fi
fi

echo ""
echo "Deploy complete."
echo "  Local:  curl http://127.0.0.1:8090/api/healthz"
echo "  Public: https://${DOMAIN}/"
echo ""
echo "Logs: docker logs -f compliance-copilot-api-1"
