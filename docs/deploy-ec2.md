# Deploy Compliance Copilot on EC2 (alongside ECC)

Deploy CC on the **same EC2 box** that runs ECC (`ecc.networktopology.online`).
CC gets its own Docker Compose project, pgvector database, and nginx vhost at
`cc.networktopology.online`. ECC is not modified.

**Prerequisites**

- SSH access to the EC2 instance (Ubuntu 24.04)
- DNS **A record**: `cc.networktopology.online` → EC2 public IP
- Cognito app client callback + sign-out URLs include `https://cc.networktopology.online/`
- AWS IAM user with `bedrock:InvokeModel` (dedicated for CC — do not reuse ECC's key)
- Code on the box (git clone or rsync from your laptop)

---

## Quick deploy (on the EC2 box)

```bash
cd ~/ComplianceCopilot

# 1) Env files (first time only)
cp .env.compose.example .env
cp backend/.env.example backend/.env          # fill AWS + Cognito
cp frontend/.env.production.ec2.example frontend/.env.production

# 2) Run the deploy script (swap + docker + nginx + optional certbot)
./scripts/deploy-on-box.sh --domain cc.networktopology.online
```

From your **laptop** (push code without git):

```bash
./scripts/push-to-ec2.sh ubuntu@<EC2_IP> ~/.ssh/your-key.pem
ssh -i ~/.ssh/your-key.pem ubuntu@<EC2_IP> 'cd ~/ComplianceCopilot && ./scripts/deploy-on-box.sh'
```

---

## Step-by-step

### 1. Security group

Inbound rules (same as ECC):

| Type  | Port | Source    |
|-------|------|-----------|
| SSH   | 22   | Your IP   |
| HTTP  | 80   | 0.0.0.0/0 |
| HTTPS | 443  | 0.0.0.0/0 |

Do **not** open 8090, 8000, or 5433 publicly.

### 2. DNS

```
cc.networktopology.online  →  <EC2_PUBLIC_IP>
```

Verify: `dig +short cc.networktopology.online`

### 3. Cognito (AWS Console)

User pool → App client → add:

- **Callback URL:** `https://cc.networktopology.online/`
- **Sign-out URL:** `https://cc.networktopology.online/`

Keep `http://localhost:8090/` if you still test locally.

### 4. Environment files

**Root `.env`** (compose variable substitution — postgres password):

```bash
cp .env.compose.example .env
# Edit POSTGRES_PASSWORD to a strong value
```

**`backend/.env`**:

```bash
cp backend/.env.example backend/.env
```

Set at minimum:

```env
ENVIRONMENT=production
CORS_ORIGINS=https://cc.networktopology.online,http://localhost:8090
AUTH_MODE=cognito
COGNITO_REGION=ap-south-1
COGNITO_USER_POOL_ID=ap-south-1_zRp8xSlt0
COGNITO_APP_CLIENT_ID=2rh9036lfbpea2r4uu4a74tlnc
AWS_REGION=ap-south-1
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
```

`DATABASE_URL` in `backend/.env` is **overridden** by `docker-compose.yml` to point
at the pgvector service — you do not need to change it for Docker deploy.

**`frontend/.env.production`** (baked into the Docker image at build):

```bash
cp frontend/.env.production.ec2.example frontend/.env.production
```

Must include `VITE_COGNITO_REDIRECT_URI=https://cc.networktopology.online/`.

### 5. Swap (recommended on t2.medium)

The deploy script adds a 4 GiB swapfile if none exists. Vite builds can OOM
without swap on a 3.8 GiB instance.

### 6. Start containers

```bash
docker compose -f docker-compose.yml -f docker-compose.prod.yml up --build -d
```

Prod overlay:

- pgvector + API: **internal only** (no host ports)
- frontend: `127.0.0.1:8090` → serves SPA and proxies `/api/` to the API container

### 7. Host nginx + TLS

```bash
sudo cp infra/nginx/host-cc.conf /etc/nginx/sites-available/cc
sudo ln -sf /etc/nginx/sites-available/cc /etc/nginx/sites-enabled/cc
sudo nginx -t && sudo systemctl reload nginx
sudo certbot --nginx -d cc.networktopology.online
```

Certbot upgrades the vhost to HTTPS automatically.

---

## Verify

```bash
# On the box
curl -s http://127.0.0.1:8090/api/healthz
curl -sI http://cc.networktopology.online
curl -sI https://cc.networktopology.online

docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
docker logs compliance-copilot-api-1 --tail 20
```

In a browser:

1. Open `https://cc.networktopology.online`
2. Sign in with Cognito
3. Upload a PDF and wait for **Ready**
4. Ask a question / generate summary

---

## Updates (redeploy)

```bash
cd ~/ComplianceCopilot
git pull   # or rsync from laptop
./scripts/deploy-on-box.sh --domain cc.networktopology.online --skip-certbot
```

---

## Troubleshooting

| Symptom | Fix |
|---------|-----|
| Build OOM / killed | Ensure swap is on: `free -h`; re-run deploy script |
| `redirect_uri mismatch` | Cognito callback must exactly match `VITE_COGNITO_REDIRECT_URI` |
| 401 after login | Check API logs: `docker logs compliance-copilot-api-1 \| grep cognito` |
| 502 from nginx | `docker compose ps` — frontend must be Up on 127.0.0.1:8090 |
| Certbot fails | DNS must resolve to this server before running certbot |

---

## Architecture on the box

```
Internet :443
  → host nginx (cc.networktopology.online, Certbot TLS)
    → 127.0.0.1:8090 (CC frontend container)
      → /api/* → api:8000 (Docker internal)
      → /*     → SPA static files
            → pgvector:5432 (own volume, internal)
```

ECC on `127.0.0.1:5173` is unchanged.
