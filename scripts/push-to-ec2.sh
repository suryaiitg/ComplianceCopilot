#!/usr/bin/env bash
# Run from your LAPTOP in the ComplianceCopilot repo root.
# Rsyncs the project to EC2 (excludes node_modules, dist, secrets stay if already on box).
set -euo pipefail

if [[ $# -lt 1 ]]; then
  cat <<'EOF'
Usage: ./scripts/push-to-ec2.sh USER@HOST [SSH_KEY]

Examples:
  ./scripts/push-to-ec2.sh ubuntu@1.2.3.4 ~/.ssh/my-key.pem
  ./scripts/push-to-ec2.sh ubuntu@ecc.networktopology.online

Then SSH in and deploy:
  ssh -i ~/.ssh/my-key.pem ubuntu@HOST 'cd ~/ComplianceCopilot && ./scripts/deploy-on-box.sh'
EOF
  exit 1
fi

HOST="$1"
KEY="${2:-}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
REMOTE_DIR="~/ComplianceCopilot"

SSH_OPTS=(-o StrictHostKeyChecking=accept-new)
RSYNC_SSH="ssh ${SSH_OPTS[*]}"
if [[ -n "$KEY" ]]; then
  SSH_OPTS+=(-i "$KEY")
  RSYNC_SSH="ssh -i $KEY ${SSH_OPTS[*]}"
fi

echo "==> Rsync ${ROOT} -> ${HOST}:${REMOTE_DIR}"

rsync -avz --delete \
  --exclude '.git' \
  --exclude 'node_modules' \
  --exclude 'frontend/node_modules' \
  --exclude 'frontend/dist' \
  --exclude 'backend/.venv' \
  --exclude 'backend/__pycache__' \
  --exclude '.env' \
  --exclude 'backend/.env' \
  --exclude 'frontend/.env' \
  --exclude 'frontend/.env.production' \
  -e "$RSYNC_SSH" \
  "$ROOT/" "${HOST}:${REMOTE_DIR}/"

echo ""
echo "Push complete. Deploy on the server:"
if [[ -n "$KEY" ]]; then
  echo "  ssh -i $KEY ${HOST} 'cd ~/ComplianceCopilot && chmod +x scripts/*.sh && ./scripts/deploy-on-box.sh'"
else
  echo "  ssh ${HOST} 'cd ~/ComplianceCopilot && chmod +x scripts/*.sh && ./scripts/deploy-on-box.sh'"
fi
