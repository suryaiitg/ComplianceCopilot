# Amazon Cognito setup for Compliance Copilot

Region used below: **`ap-south-1`** (match your Bedrock region).

The backend verifies **Cognito ID tokens** (`AUTH_MODE=cognito`). The SPA uses
**Hosted UI + Authorization Code + PKCE** (public client, no client secret).

---

## 1. Create a User Pool (Console)

1. AWS Console → **Amazon Cognito** → **Create user pool**.
2. **Sign-in options:** Email (recommended) or Email + password.
3. **Password policy:** default is fine for a demo.
4. **MFA:** Optional off for internal demo.
5. **Self-registration:** Enable if you want teammates to sign up themselves;
   otherwise create users manually in the pool.
6. **Email delivery:** Cognito default (limited) is OK for demo; use SES for prod.
7. Name the pool e.g. `compliance-copilot-users` → **Create**.

Note the **User pool ID** (e.g. `ap-south-1_AbCdEfGhI`).

---

## 2. App integration → Domain

1. User pool → **App integration** → **Domain**.
2. Create a **Cognito domain** prefix, e.g. `compliance-copilot-cc` (must be
   globally unique).
3. Your Hosted UI base URL becomes:
   `https://compliance-copilot-cc.auth.ap-south-1.amazoncognito.com`

---

## 3. Create an App Client (SPA / public)

1. User pool → **App integration** → **App clients** → **Create app client**.
2. **Application type:** Single-page application (SPA).
3. **App client name:** `compliance-copilot-spa`.
4. **Client secret:** Do **not** generate one (public SPA client).
5. **Allowed callback URLs** (add all you use):
   - `http://localhost:8090/`
   - `http://localhost:5173/`
   - `https://cc.networktopology.online/`
6. **Allowed sign-out URLs** (same list).
7. **OAuth 2.0 grant types:** ✅ Authorization code grant.
8. **OpenID Connect scopes:** ✅ `openid`, ✅ `email` (optional: `profile`).
9. Save.

Note the **Client ID** (e.g. `1a2b3c4d5e6f7g8h9i0j`).

---

## 4. Configure backend (`backend/.env`)

```env
AUTH_MODE=cognito
COGNITO_REGION=ap-south-1
COGNITO_USER_POOL_ID=ap-south-1_XXXXXXXXX
COGNITO_APP_CLIENT_ID=your-client-id

# Include every origin that serves the SPA
CORS_ORIGINS=http://localhost:8090,http://localhost:5173,https://cc.networktopology.online
```

Restart the API container after changing `.env`.

---

## 5. Configure frontend

Copy `frontend/.env.example` → `frontend/.env` (local) or `frontend/.env.production`
(EC2 docker build):

```env
VITE_AUTH_MODE=cognito
VITE_COGNITO_REGION=ap-south-1
VITE_COGNITO_DOMAIN=compliance-copilot-cc
VITE_COGNITO_CLIENT_ID=your-client-id
VITE_COGNITO_REDIRECT_URI=https://cc.networktopology.online/
```

For local docker: use `http://localhost:8090/` as redirect URI.

**Docker builds** use `frontend/.env.production` (not `frontend/.env`, which is
excluded from the image). Copy the same Cognito values there, then rebuild:

```bash
docker compose up --build -d frontend
```

For local `npm run dev`, use `frontend/.env` instead.

---

## 6. Create a test user

User pool → **Users** → **Create user**:

- Email: `you@company.com`
- Temporary password → user must change on first login (Hosted UI handles this).

Or enable self-sign-up and register via the Hosted UI.

---

## 7. Verify end-to-end

1. Open the app → **Sign in with Cognito** → Hosted UI login.
2. After redirect back, you should land in the app signed in.
3. API calls send `Authorization: Bearer <id_token>`.
4. Check backend logs: `auth_mode: cognito` on startup.
5. Upload a PDF — `documents.user_id` should be the Cognito `sub` UUID.

---

## CLI equivalent (optional)

```bash
export AWS_REGION=ap-south-1

# 1) User pool
POOL_ID=$(aws cognito-idp create-user-pool \
  --pool-name compliance-copilot-users \
  --auto-verified-attributes email \
  --username-attributes email \
  --query 'UserPool.Id' --output text)

# 2) Domain prefix
aws cognito-idp create-user-pool-domain \
  --user-pool-id "$POOL_ID" \
  --domain compliance-copilot-cc

# 3) App client (SPA, auth code + PKCE)
CLIENT_ID=$(aws cognito-idp create-user-pool-client \
  --user-pool-id "$POOL_ID" \
  --client-name compliance-copilot-spa \
  --no-generate-secret \
  --allowed-o-auth-flows-user-pool-client \
  --allowed-o-auth-flows code \
  --allowed-o-auth-scopes openid email \
  --callback-urls 'http://localhost:8090/' 'https://cc.networktopology.online/' \
  --logout-urls 'http://localhost:8090/' 'https://cc.networktopology.online/' \
  --supported-identity-providers COGNITO \
  --query 'UserPoolClient.ClientId' --output text)

echo "POOL_ID=$POOL_ID"
echo "CLIENT_ID=$CLIENT_ID"
```

---

## Troubleshooting

| Symptom | Fix |
|--------|-----|
| `403` on `POST /api/auth/dev-login` | Frontend was built in **dev** mode while backend is **cognito**. You should see **Sign in with Cognito**, not an email form. Copy Cognito vars to `frontend/.env.production` and `docker compose up --build -d frontend`. |
| Hosted UI 404 / blank page after clicking sign-in | Check the **authorize** endpoint, not OIDC discovery. Managed Login domains often return 404 on `/.well-known/openid-configuration` but still work: `curl -sI "https://YOUR-PREFIX.auth.ap-south-1.amazoncognito.com/oauth2/authorize?client_id=...&response_type=code&redirect_uri=..."` should return **302**. If that fails, fix `VITE_COGNITO_DOMAIN` (prefix only, from App integration → Domain). |
| `redirect_uri mismatch` | Callback URL in Cognito must **exactly** match `VITE_COGNITO_REDIRECT_URI` (trailing slash matters). |
| `401` on `/api/documents` right after Cognito login | Backend rejected the ID token. Check API logs: `docker logs compliance-copilot-api-1 2>&1 | grep cognito_token_verify_failed`. Common fix: ensure `COGNITO_APP_CLIENT_ID` matches the SPA client and the backend verifies ID tokens with `verify_at_hash: False` (the SPA only sends the ID token, not the access token). |
| CORS errors | Add the SPA origin to `CORS_ORIGINS` in backend `.env`. |
| Login works locally but not on EC2 | Rebuild frontend with prod `.env.production`; dev build still has `localhost` redirect. |
| `Signing key not found` | Wrong `COGNITO_REGION` or `COGNITO_USER_POOL_ID`. |

---

## Dev mode fallback

Keep `AUTH_MODE=dev` on the backend and `VITE_AUTH_MODE=dev` on the frontend
for passwordless email-only sign-in during local hacking — no Cognito required.
