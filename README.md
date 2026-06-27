# Compliance Copilot

An AI-powered web application that ingests compliance documents (PDF), answers
questions grounded **only** in the uploaded document (RAG), and generates a
structured compliance risk summary.

This repository is the implementation of the RegVia technical assessment. The
README is written **plan-first**: it documents the target architecture, the key
engineering decisions (and their cost/learning trade-offs), and the phased build
plan. Code is added incrementally per the phases below.

> Status: **Implemented (EC2 demo path).** Backend (FastAPI + RAG + pgvector +
> Bedrock + pluggable auth), frontend (React/Vite SPA), and Docker/compose +
> host-nginx infra are in place. The serverless AWS design (§9.B) remains the
> documented future target.

> **Deployment approach (current):** For the first team demo we run as
> **containers on an existing EC2 box** alongside another app (ECC), sharing the
> host's Postgres. The fully serverless AWS design below remains the **target**
> we migrate to afterwards. See §9 for both phases.

---

## 1. Product Overview

**User flow**

1. User uploads a compliance PDF.
2. Backend extracts text, chunks it, embeds the chunks, and stores them.
3. User watches processing status flip to *Ready*.
4. User chats with the document — answers cite the source pages/chunks and
   explicitly say when the answer is *not in the document*.
5. User opens the **Compliance Summary** view: key obligations, potential risks,
   gaps/missing information, and recommended actions.

**Core capabilities (from the assessment)**

- Document upload & processing (PDF → text → chunks → embeddings → store)
- RAG question answering with citations + "not found" handling
- Structured compliance risk summary
- Simple, usable UI (upload, status, chat, summary)
- Clean backend APIs
- Reproducible cloud deployment with a public URL

---

## 2. High-Level Architecture

The stack is **AWS-first and serverless-where-it-pays-off**. Compute scales to
zero, we pay per request, and there is no EC2/EKS to babysit.

```mermaid
flowchart TB
  subgraph Client
    U[User Browser]
  end

  subgraph Edge["AWS Edge / Static"]
    CF[CloudFront]
    S3W[(S3 - SPA static site)]
  end

  subgraph Auth["Auth"]
    COG[Amazon Cognito<br/>user pool + JWT]
  end

  subgraph API["API Layer (serverless)"]
    APIGW[API Gateway HTTP API<br/>JWT authorizer]
    LAPI[Lambda: FastAPI app<br/>Mangum adapter]
    LURL[Lambda Function URL<br/>streaming chat]
  end

  subgraph Async["Async Processing"]
    S3DOCS[(S3 - raw PDFs)]
    Q[SQS queue]
    LPROC[Lambda: document processor<br/>extract - chunk - embed - store]
  end

  subgraph Data["Data + AI"]
    PG[(Aurora Serverless v2<br/>PostgreSQL + pgvector)]
    BR[Amazon Bedrock<br/>Titan Embeddings + Nova]
    SM[Secrets Manager / SSM]
  end

  U --> CF --> S3W
  U -->|login| COG
  COG -.JWT.-> APIGW
  U -->|REST| APIGW --> LAPI
  U -->|stream| LURL
  LAPI -->|presigned PUT| S3DOCS
  S3DOCS -->|ObjectCreated| Q --> LPROC
  LPROC --> BR
  LPROC --> PG
  LAPI --> PG
  LAPI --> BR
  LURL --> PG
  LURL --> BR
  LAPI --> SM
  LPROC --> SM
```

### RAG pipeline (data flow)

```
Upload → S3 → SQS → Processor Lambda
  ├─ Extract text per page (pypdf / pdfplumber)
  ├─ Recursive chunking (~800 tokens, ~120 overlap), keep page_number + offsets
  ├─ Embed each chunk (Bedrock Titan Text Embeddings v2, 1024-dim)
  └─ Store chunk + embedding + page metadata in Postgres (pgvector)

Question → Embed query → pgvector top-k cosine search (+ optional keyword hybrid)
  → Build grounded prompt (context + citation + "say if unknown" instructions)
  → Bedrock Nova Lite → answer + cited chunks (page numbers)

Summary → Map over chunks (or top obligations-bearing chunks) → Bedrock Nova Pro
  with structured/tool-use output → { obligations, risks, gaps, recommendations }
```

---

## 3. Technology Choices

| Layer | Choice | Why |
|---|---|---|
| Frontend | **React + Vite (SPA)** on **S3 + CloudFront** | Cheapest, fully static, scales to zero. No SSR server needed for a chat UI. |
| Backend API | **Python + FastAPI** on **AWS Lambda** (container image) via **API Gateway HTTP API** | Per-request billing, scale-to-zero, your requested stack. `Mangum` adapts FastAPI to Lambda. |
| Streaming chat | **Lambda Function URL** (response streaming) | API Gateway buffers responses; Function URLs stream tokens for a real chat feel (bonus). |
| Async processing | **S3 event → SQS → Lambda** | Decouples slow embedding work from the request path (background processing bonus); retries + DLQ for reliability. |
| Database | **PostgreSQL** (Aurora Serverless v2) | Your requested DB. One engine for relational **and** vector data. |
| Vector store | **pgvector** extension in the same Postgres | Avoids a second datastore; simpler ops; good enough at this scale. |
| Embeddings | **Bedrock Titan Text Embeddings v2** (`amazon.titan-embed-text-v2:0`, **1024-dim**) | Cheap, solid quality, native to Bedrock; matches ECC's proven setup → `vector(1024)`. |
| LLM | **Bedrock Amazon Nova** — Nova Lite for chat, Nova Pro for summary (region **ap-south-1**) | Verified working on this account/region. **Claude requires the Anthropic use-case form** (not enabled here), so Nova is the pragmatic default; Claude can be swapped in later via env. |
| Auth | **Amazon Cognito** (user pool + JWT authorizer) | Per-user document isolation in the first build pass; offloads auth from app code. |
| Object storage | **S3** | Raw PDFs + static site. |
| Secrets/config | **Secrets Manager** (DB creds) + **SSM Parameter Store** (config) | Secrets management criterion; no secrets in code. |
| IaC | **AWS CDK (Python)** | Single language with the backend; covers the "Infrastructure as Code" bonus. |
| CI/CD | **GitHub Actions** | Build, test, deploy on push (bonus). |
| Observability | **CloudWatch** logs/metrics + **X-Ray** tracing + structured JSON logs | Monitoring bonus; production-mindedness. |

---

## 4. Key Decisions & Trade-offs

These are the calls I'm making, with the reasoning so we can revisit any of them.
This is where the **cost vs. learning** tension lives.

1. **Lambda over ECS Fargate for the API. ✅ Confirmed.**
   Lambda is the most serverless and the cheapest at assessment-scale traffic
   (scale to zero, no idle cost). Fargate would be a richer "containers +
   ALB + autoscaling" learning exercise but costs ~$15–30/mo idle.
   *Decision:* Lambda. The FastAPI app stays container-based so we **could**
   switch to Fargate later with little rework; Fargate is documented only as a
   fallback for long-running/large-batch needs.

2. **Database: local-first now, cloud engine deferred. ✅ Confirmed approach.**
   We build and validate the entire RAG flow against **Postgres + pgvector in
   Docker** locally first, so the cloud DB choice doesn't block progress. When we
   deploy, we'll pick between two pre-vetted options, both pgvector-capable:
   - **Aurora Serverless v2 + RDS Data API** — HTTP interface, so Lambdas need
     **no VPC** and we avoid a **NAT Gateway (~$32/mo)**; scales toward zero when
     idle. Trade-off: per-call overhead, some driver limits.
   - **RDS `db.t4g.micro` in a VPC** (~$12/mo flat) + VPC gateway/interface
     endpoints — predictable bill, more "classic" networking learning.
   *Decision:* Code against a DB-engine-agnostic data layer (SQLAlchemy +
   Alembic) so either target is a config swap at deploy time.

3. **pgvector instead of a dedicated vector DB (OpenSearch / Pinecone).**
   One database to run, back up, and reason about. At single-/few-document scale
   pgvector is plenty. OpenSearch Serverless has a meaningful minimum cost.
   *Decision:* pgvector now; revisit if corpus grows large.

4. **Amazon Nova for inference (not Claude), region ap-south-1. ✅ Verified.**
   ECC already runs Bedrock in **`ap-south-1`** with **Nova 2 Lite**
   (`global.amazon.nova-2-lite-v1:0`) + **Titan Embed v2 (1024-dim)**. Its `.env`
   notes **Claude needs the Anthropic use-case form** (not enabled on this
   account), so defaulting to Claude would block us.
   *Decision:* Nova Lite for chat (cheap/fast), Nova Pro for the summary
   (stronger reasoning), all **configurable via env** so Claude/other models drop
   in later. Nova uses **inference-profile IDs** (e.g. `global.amazon.nova-*`),
   not bare model IDs — keep that in the client config.

5. **Async (SQS) processing instead of inline in the upload request.**
   Embedding a large PDF can exceed a friendly request timeout. Async gives us
   status tracking, retries, and a dead-letter queue.
   *Decision:* Upload returns immediately with a `document_id`; UI polls status.

6. **Citations via stored page numbers + chunk offsets.**
   Each chunk keeps `page_number` and character offsets so answers can point at
   real locations, and we can return the supporting snippets.

7. **Hallucination control.**
   Strict "answer only from context" prompt, a similarity threshold below which we
   return "not found in the document," and we surface the retrieved chunks so the
   user can verify.

8. **Authentication is in the first build pass (not a bonus). ✅ Confirmed.**
   We use **Amazon Cognito** (Hosted UI / user pool) for sign-up/sign-in. The SPA
   obtains a JWT; API Gateway validates it with a **JWT authorizer**, and
   documents are scoped to the owning user. This makes the app genuinely
   multi-user from day one and strengthens the deployment/security criteria.

9. **Custom RAG over Bedrock Knowledge Bases. ✅ Confirmed.**
   Bedrock KB is fully-managed RAG (chunk → embed → store → retrieve + cite), but
   it only attaches to *managed* vector stores (OpenSearch Serverless, Aurora
   pgvector, Pinecone, …) — it **cannot use the EC2's local Postgres**, it adds
   managed-store cost, and it abstracts away the chunking / retrieval / prompt /
   citation work the assessment **explicitly grades (20%)**.
   *Decision:* hand-build the RAG pipeline on **pgvector**, kept behind a
   retrieval interface. KB stays documented as the managed alternative for the
   serverless target (§9.B), optionally prototyped on the side to learn it.

**Assumptions**

- Authenticated, per-user document isolation via Cognito from the first pass.
- English-language, text-based (not scanned-image) PDFs in the primary path;
  OCR (Textract) is a future enhancement.
- "Compliance" output is illustrative, not legal advice (per the brief).
- Bedrock region **`ap-south-1`** (matching ECC); models **Nova Lite/Pro** +
  **Titan Embed v2**. Claude is opt-in once the Anthropic use-case form clears.

---

## 5. Repository Structure

```
ComplianceCopilot/
├── README.md
├── docker-compose.yml          # pgvector + api + frontend (local)
├── docker-compose.prod.yml     # EC2 overlay: localhost-only, frontend :8090
├── backend/                    # FastAPI application (containerized)
│   ├── app/
│   │   ├── api/routes/         # health, auth, documents, chat, summary
│   │   ├── rag/                # extract, chunk, embeddings, retrieval, prompts, pipeline
│   │   ├── services/           # bedrock (Titan + Nova), storage
│   │   ├── db/                 # models (pgvector), session
│   │   ├── core/               # config, logging, errors, security (auth)
│   │   └── schemas.py          # request/response DTOs
│   ├── alembic/                # migrations (pgvector extension + tables)
│   ├── Dockerfile + entrypoint.sh
│   └── requirements.txt, .env.example
├── frontend/                   # React + Vite SPA (login, upload, status, chat, summary)
│   ├── src/{api,components}/ ...
│   ├── Dockerfile + nginx.conf
│   └── package.json, .env.example
└── infra/nginx/                # host-cc.conf (cc.networktopology.online vhost)
```

> The serverless target (§9.B) would add `infra/` CDK stacks and
> `.github/workflows/` — not built yet, since the current path is the EC2 demo.

---

## 6. Backend API (planned surface)

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/documents` | Create a document record; returns `document_id` + presigned S3 upload URL |
| `POST` | `/documents/{id}/process` | (Optional) trigger processing; normally auto via S3 event |
| `GET` | `/documents/{id}` | Status + metadata (`uploaded` → `processing` → `ready`/`failed`) |
| `GET` | `/documents` | List documents (multi-doc bonus) |
| `POST` | `/documents/{id}/chat` | Ask a question → grounded answer + citations |
| `GET` | `/documents/{id}/chat/stream` | Streaming variant (Lambda Function URL) |
| `POST` | `/documents/{id}/summary` | Generate/refresh compliance summary |
| `GET` | `/documents/{id}/summary` | Fetch cached summary |
| `GET` | `/healthz` | Health check (public) |

All routes except `/healthz` require a valid Cognito JWT; documents are filtered
by the authenticated `user_id`.

**Data model (Postgres)**

- `documents(id, user_id, filename, s3_key, status, page_count, error, created_at, updated_at)`
- `chunks(id, document_id, chunk_index, page_number, content, embedding vector(1024), tsv tsvector)`
- `summaries(id, document_id, payload jsonb, model, created_at)`
- `messages(id, document_id, role, content, citations jsonb, created_at)` *(chat history; optional)*

---

## 7. Implementation Plan (phases)

Each phase is independently demoable and committable.

- **Phase 0 — Scaffolding & local dev**
  - Monorepo layout, FastAPI skeleton, React+Vite skeleton.
  - `docker-compose` with Postgres+pgvector for local RAG end-to-end before any cloud.
- **Phase 1 — Core RAG (local)**
  - PDF extraction, chunking, Bedrock embeddings, pgvector store + search.
  - Chat endpoint with citations + "not found" handling.
- **Phase 2 — Compliance summary**
  - Structured (tool-use/JSON) summary: obligations, risks, gaps, recommendations.
- **Phase 3 — Authentication (Cognito)**
  - User pool + Hosted UI, JWT validation, per-user document scoping (`user_id`).
- **Phase 4 — Frontend**
  - Login + upload + processing status + chat + summary views; wire to API.
- **Phase 5 — Async processing**
  - S3 event → SQS → processor Lambda; status lifecycle + DLQ/retries.
- **Phase 6 — Infrastructure as Code (CDK)**
  - S3+CloudFront, Lambda+API GW (JWT authorizer), Cognito, chosen Postgres
    target, SQS, IAM, Secrets Manager, Bedrock permissions.
- **Phase 7 — CI/CD + observability**
  - GitHub Actions (test/build/deploy), CloudWatch dashboards, X-Ray, alarms.
- **Phase 8 — Polish & remaining bonuses**
  - Streaming responses, hybrid retrieval, eval harness, multi-document support.

> Confirmed scope for the **first build pass**: Core (upload, RAG, summary, UI,
> deploy) **+ Authentication** (Phases 0–6). Remaining bonuses follow in 7–8.

---

## 8. Setup Instructions (to be filled in as code lands)

**Prerequisites**

- AWS account with **Bedrock model access enabled** (Titan Embeddings v2 + Nova)
  in **`ap-south-1`**, and a dedicated IAM key scoped to `bedrock:InvokeModel`.
- Docker + Docker Compose. (For the hot-reload path: Python 3.12+, Node 20+.)

**Quickest path — full stack via Docker Compose**

```bash
cp backend/.env.example backend/.env     # fill AWS_ACCESS_KEY_ID / SECRET
docker compose up --build
# Frontend:  http://localhost:8090
# API docs:  http://localhost:8000/docs
# Postgres:  localhost:5433 (CC's own pgvector container)
```

The API container runs `alembic upgrade head` on start (creates the `vector`
extension + tables), then serves uvicorn. Auth defaults to `AUTH_MODE=dev`, so
you sign in with just an email — no Cognito pool required.

**Hot-reload dev (optional)**

```bash
# 1. Just the database
docker compose up -d pgvector            # exposes localhost:5433

# 2. Backend (uses backend/.env; DATABASE_URL already points at :5433)
cd backend && uv pip install -r requirements.txt   # or pip in a venv
alembic upgrade head
uvicorn app.main:app --reload            # http://localhost:8000

# 3. Frontend (Vite proxies /api -> :8000)
cd ../frontend && npm install && npm run dev   # http://localhost:5173
```

---

## 9. Deployment

### 9.A — Current: shared EC2 with ECC (demo)

We reuse an existing **t2.medium** that already runs another app (ECC) and a
local Postgres. CC runs **next to** ECC without disrupting it.

**Coexistence rules**

- **Routing:** add a new nginx host vhost for `cc.networktopology.online`; leave
  the existing `ecc.networktopology.online` vhost untouched (nginx routes by
  `server_name`). TLS via `certbot --nginx -d cc.networktopology.online`.
- **Ports:** ECC's prod overlay publishes **only `127.0.0.1:5173`** (all other
  bindings reset). CC binds localhost-only on free ports: CC frontend
  `127.0.0.1:8090`, CC FastAPI `127.0.0.1:8000`. Host nginx proxies cc → 8090 and
  `/api/` → 8000.
- **Database — CC runs its own pgvector container (decided).** ECC's DB is
  `postgres:16-alpine` (verified): no pgvector, **Alpine/musl**, and **not
  published to the host** (internal Docker network only). Rather than alter
  ECC's image/volume — the official `pgvector/pgvector` image is Debian/glibc and
  reusing ECC's musl volume across that boundary risks text-collation/index
  corruption — CC runs a **dedicated `pgvector/pgvector:pg16` container** with its
  own volume on the same box. Still one Postgres per app on shared compute, zero
  risk to ECC. CC DB: `compliance_copilot`, role `cc_app`, `CREATE EXTENSION vector`.
- **PDF storage:** local disk volume on the box (no S3 in this phase).
- **Async processing:** FastAPI `BackgroundTasks` (no SQS/Lambda yet).
- **Auth:** Cognito still used (it's independent of where compute runs).
- **Bedrock credentials:** the instance has **no IAM role** (verified: `aws` CLI
  absent, IMDS `iam/info` empty). ECC reaches Bedrock via **static AWS keys in
  container env vars** (`env_file: .env`). CC uses **region `ap-south-1`** and a
  **dedicated IAM user** (`bedrock:InvokeModel` on the Nova/Titan model ARNs
  only) in CC's own gitignored `.env` — **do not reuse ECC's broad key.**

**Verified on the box / in the ECC repo (2026-06-26)**

- Docker network `enterprise-customer-copilot_default` (172.18.0.0/16); ECC
  Postgres alias `postgres` @ 172.18.0.8, creds `ecc`/`ecc` DB (dev-grade, no
  `postgres` superuser) — confirms CC should stay isolated in its own container.
- Prod ports: only `127.0.0.1:5173` is published; Postgres/services are network-
  internal. CC just avoids 5173.
- Bedrock: `AWS_REGION=ap-south-1`, chat **Nova 2 Lite**, embed **Titan v2
  (1024-dim)**, chunking 800/100. Claude gated behind the Anthropic use-case form.
- Capacity: 2 vCPU, **3.8 GiB RAM, ~2.9 GiB available, `Swap: 0B`**; disk 18 GiB
  free; CPU idle (load ~0.04). Headroom exists, but **no swap is the main risk.**
- nginx: ECC vhost is Certbot-managed (HTTP→HTTPS redirect, ECDSA cert ~73 days).
- ⚠️ ECC's `.env` holds live AWS + Pinecone keys in plaintext (gitignored, not
  committed). Recommend a separate scoped key for CC and rotating ECC's.

```
                      ┌─────────────── host nginx (:80/:443) ───────────────┐
ecc.networktopology…  │ server_name ecc…  → 127.0.0.1:5173  (ECC, unchanged) │
cc.networktopology…   │ server_name cc…   → 127.0.0.1:8090  (CC frontend)     │
                      └──────────────────────────────────────────────────────┘
                                          │
                       CC frontend container (nginx :8090)
                          serves SPA + proxies /api/ ─┐
                                                      ▼
                              CC API (FastAPI :8000, internal)
                                          │
                            CC pgvector container (own volume)
                              └── compliance_copilot DB (pgvector) ──┘
```

**Resource note (verified: 3.8 GiB RAM, no swap):** runtime footprint is fine
(FastAPI light; Bedrock inference is remote). The real risk is a **Vite
production build OOM-ing with no swap** — possibly killing an ECC container.
Mitigations: **add a 4 GiB swapfile** before building, and/or **build the
frontend in CI / locally and ship the static `dist`** rather than building on the
box.

**Pre-build checklist on the box**

1. `sudo fallocate -l 4G /swapfile && sudo chmod 600 /swapfile && sudo mkswap /swapfile && sudo swapon /swapfile` (persist in `/etc/fstab`).
2. Grab ECC's Bedrock config to reuse: `docker exec enterprise-customer-copilot-agent-orchestrator-1 env | grep -i aws` (region + credential method); mint a dedicated IAM user for CC.
3. Point DNS: A record `cc.networktopology.online → <EC2 public IP>`, then `certbot --nginx -d cc.networktopology.online`.

CC lives in its own compose project (`name: compliance-copilot`) so it starts and
stops independently of ECC. With CC's own pgvector container, CC needs **no
attachment to ECC's network**.

**Deploy steps on the box** — see **[docs/deploy-ec2.md](docs/deploy-ec2.md)** for the full guide.

```bash
git clone git@github.com:suryaiitg/ComplianceCopilot.git && cd ComplianceCopilot
cp .env.compose.example .env
cp backend/.env.example backend/.env      # set AWS keys, AUTH_MODE=cognito, Cognito IDs
cp frontend/.env.production.ec2.example frontend/.env.production
./scripts/deploy-on-box.sh --domain cc.networktopology.online
```

Or from your laptop: `./scripts/push-to-ec2.sh ubuntu@<EC2_IP> ~/.ssh/key.pem`

### 9.B — Target: serverless AWS (later)

```bash
cd infra
cdk bootstrap            # first time per account/region
cdk deploy --all         # provisions S3/CloudFront, Lambda, Aurora, SQS, etc.
```

CI/CD (GitHub Actions) deploys on merge to `main`. The public URL is the
CloudFront distribution domain; the SPA calls the API Gateway endpoint. The
DB-agnostic data layer and containerized FastAPI app make this migration a
config/packaging change rather than a rewrite.

---

## 10. Cost Posture (rough, assessment-scale, ap-south-1)

| Service | Idle | Notes |
|---|---|---|
| Lambda + API Gateway | ~$0 | Pay per request; free tier covers light use. |
| Cognito | ~$0 | Generous free monthly active user tier. |
| S3 + CloudFront | ~$0–1 | Tiny static site + a few PDFs. |
| Aurora Serverless v2 | low when scaled down | Biggest variable; scales with ACU. Swap to RDS `t4g.micro` (~$12/mo) for a flat, predictable bill. |
| SQS | ~$0 | Free tier. |
| Bedrock | per token | Nova Lite is inexpensive; Nova Pro only for summaries. |
| Secrets Manager | ~$0.40/secret/mo | |

The largest knob is the database. If a predictable flat cost is preferred over
scale-to-zero, switch to RDS `t4g.micro` (decision #2).

---

## 11. Future Improvements

- OCR for scanned PDFs (Amazon Textract).
- Hybrid retrieval (pgvector + `tsvector` keyword) and a re-ranker.
- Multi-document / cross-document Q&A and collections.
- RAG evaluation harness (faithfulness, retrieval hit-rate, citation accuracy).
- Caching layer for repeated questions; conversation memory.
- Fargate option for long-running/large-batch processing if needed.

---

## 12. Mapping to Evaluation Criteria

- **Architecture & system design:** clear component separation, async decoupling,
  documented trade-offs (§4).
- **Code quality:** typed FastAPI, layered structure, validation, structured
  logging, tests (§5–6).
- **AI/RAG:** chunking strategy, pgvector retrieval, citation + hallucination
  handling, task-specific models (§2, §4).
- **Product/UX:** upload→status→chat→summary flow with verifiable citations (§1).
- **Deployment/DevOps:** CDK IaC, GitHub Actions, Secrets Manager, CloudWatch
  (§7–9).
- **Documentation:** this README + architecture diagram + demo video.
```
