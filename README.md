# in@

**AI-assisted document intake, with a human in the loop and an auditable path into the systems of record.**

`in@` receives business documents, extracts their text and structured metadata with an LLM, routes them to a reviewer, and delivers approved documents to downstream systems through connectors. It is the intake and routing layer between messy real-world files and the systems that must not receive messy real-world files.

---

## Why in@

Business documents arrive as PDFs, phone photos, scans, and receipts. The information in them has to end up in an invoicing system, an expense system, or an archive — usually by someone opening the file, reading it, and retyping the important parts. That work is slow, repetitive, and quietly error-prone, and the errors surface later in accounting.

Fully automated extraction is not a safe answer for financial documents. A model can read a number confidently and still be wrong. A wrong invoice number, TIN, date, or line item is worse than no automation at all, because it enters the books looking authoritative.

`in@` takes the middle path:

- **AI does the first pass.** It reads the document, classifies it, extracts typed metadata, scores its confidence, and writes a reviewer-facing summary.
- **A human decides.** Every document lands in a review queue. The reviewer can correct fields, change the document type, reject it, or approve it.
- **Only approved documents leave.** Approval triggers delivery to configured connectors, with idempotency, retries, and a full audit trail.
- **The platform learns the business, not just the document.** Per-tenant business context — customers, vendors, products, expense categories, terminology — is injected into every LLM call, so extraction fits the organization instead of a generic template.

The result is less manual entry without giving up control of the ledger.

---

## What it does

| Capability | Detail |
| --- | --- |
| Multi-format intake | PDF, JPEG, PNG, TIFF; multi-file submissions; optional caller-supplied text to skip OCR |
| Document storage | In production, originals are stored in **Amazon S3**, with short-lived presigned URLs for review and dispatch |
| Malware scanning | New S3 uploads are scanned automatically by **Amazon GuardDuty Malware Protection for S3** |
| Text extraction | Native PDF text via `pypdf`; scanned pages and images through **Amazon Textract** OCR in the cloud |
| Classification | Chooses one of the tenant's document types, with confidence |
| Typed metadata extraction | Per-type field schemas compiled into Pydantic models; validation and partial-extraction handling |
| Review workflow | Queue, per-document review page, corrections, type changes, reject, approve, retry failed dispatch |
| Audit trail | Every meaningful step and correction recorded per document |
| Connectors | Approve-to-webhook delivery per document type, with contract adapters, retries, and idempotency |
| Multi-tenancy | Organization derived from identity; isolated MongoDB database per tenant; optional per-tenant S3 storage |
| Notifications | Review and dispatch notifications through Catch (email, Telegram, SMS) |
| Admin console | Connectors, document types, business context, storage, and audit lookup |
| Usage accounting | Per-step LLM tokens, latency, and cost stored on the document |

### Built-in document types

`in@` ships with system document types for incoming invoices, outgoing invoices, withholding receivables, withholding payables, contracts, purchase orders, HR letters, bank statements, and general letters. Tenants can add custom types with their own fields through the admin UI or API.

Connectors currently target **efoy**, the truwrk invoicing and expense system:

- Outgoing invoices become efoy invoice drafts.
- Incoming invoices become efoy bill drafts.
- Withholding receivables attach to the outgoing invoice named on the receipt and record the actual amount withheld.
- Withholding payables are capture-only; their dispatch contract is deliberately deferred.

---

## Architecture

### Runtime topology

```mermaid
flowchart LR
  Client["API client / uploader"] -->|"session cookie or X-Api-Key"| API["FastAPI API"]
  Reviewer["Review UI"] -->|"cookie"| API

  API -->|"store original"| S3[("Amazon S3")]
  GD["Amazon GuardDuty<br/>Malware Protection for S3"] -.->|"scans new objects"| S3
  API -->|"write document + audit"| Mongo[("MongoDB")]
  API -->|"enqueue process_document"| Queue[("Redis / Taskiq")]

  Queue --> Worker["Taskiq worker"]
  Worker --> Extractor["Text extractor"]
  Extractor -->|"native PDF text"| Worker
  Extractor -->|"cloud OCR"| Textract["Amazon Textract"]

  Worker -->|"classify, extract, summarize"| LLM["OpenRouter LLM"]
  Worker -->|"PendingReview + audit"| Mongo
  Worker -->|"review notification"| Catch["Catch notifier"]

  API -->|"approve + enqueue dispatch_document"| Queue
  Worker --> Dispatcher["Dispatcher"]
  Dispatcher -->|"contract payload + X-Api-Key"| Connector["efoy / webhook connector"]
```

In development, `INAT_TASKIQ_BROKER=memory` runs tasks in-process through `taskiq-fastapi`, so no worker is needed. In production the broker is Redis and a dedicated worker process consumes the queue.

### The pipeline

```text
Upload
  -> validate type and size
  -> store original in Amazon S3
  -> create Document (Received) + audit entry
  -> enqueue process_document

process_document
  -> text extraction (native PDF text, supplied text, or Amazon Textract OCR)
  -> classification against the tenant's document types
  -> metadata extraction against the type's field schema
  -> summary generation
  -> status PendingReview
  -> review notification (if configured)

Review
  -> correct fields / change type / reject
  -> approve (blocked when required fields are missing)

dispatch_document
  -> resolve enabled connectors for the document type
  -> adapt metadata to the connector contract
  -> deliver with bounded exponential retries
  -> status Completed or DispatchFailed
  -> notify and audit the outcome
```

### Cloud document handling

In production, the document bytes are handled by managed AWS services rather than the application host:

- **Amazon S3** is the system of record for original documents. `in@` writes every upload to the configured S3 bucket and uses short-lived presigned URLs for reviewer and connector access.
- **Amazon GuardDuty Malware Protection for S3** is enabled on the document bucket. GuardDuty automatically scans each new object when it is uploaded and emits findings for potentially malicious files, adding a malware check that is independent of the application process. See the [AWS documentation](https://docs.aws.amazon.com/guardduty/latest/ug/gdu-malware-protection-s3.html).
- **Amazon Textract** performs OCR in the cloud for scanned pages and images, extracting printed text, handwriting, forms, tables, and invoice or receipt fields. No OCR engine runs on the application host. See the [Textract documentation](https://docs.aws.amazon.com/textract/latest/dg/what-is.html).

Local development substitutes RustFS for Amazon S3 and the OpenRouter vision adapter for Textract. Both storage backends use the same S3 API.

### Identity and tenancy

There is no separate service key and no caller-supplied organization. Every request authenticates through **truAuth**:

- A session cookie from the review/admin UI, or an `X-Api-Key` presented by a service.
- truAuth resolves the key or session to a user and an `orgId`.
- `in@` derives tenancy exclusively from that identity.

Each organization gets its own MongoDB database named `tenant_<orgId>`, containing its documents, document types, connectors, settings, and counters. Platform-level data lives in the `inat` system database: tenants, users mirrored from truAuth, organization names, and connector indexes.

The same API key pattern is used server-to-server: efoy connectors authenticate with a truAuth API key acting as its owner, so one key carries one identity across in@ and efoy (see ADR-0001).

### Document model

A document is the unit of processing. Its status moves through:

```text
Received -> Processing -> PendingReview -> Approved -> Dispatching -> Completed
                              |                            |
                              +-> Rejected                 +-> DispatchFailed -> Dispatching (retry)

Any processing failure -> Failed
```

Metadata is not free-form. Each document type defines a list of typed fields (`string`, `number`, `date`, `currency`, `email`, `line_items`), which `in@` compiles into a Pydantic model at runtime. The same schema drives LLM structured output, reviewer validation, and connector payloads.

Documents also carry:

- Extracted text (used by the pipeline, not surfaced for search)
- Classification confidence and a human-readable summary
- LLM usage entries per step (model, tokens, latency, cost)
- Dispatch results per connector
- An append-only audit trail of received, stored, classified, extracted, summarized, corrected, approved, dispatched, and failed events

### Design decisions

Architecture decisions are recorded as ADRs in [`docs/adr/`](docs/adr/):

- [`0001`](docs/adr/0001-efoy-api-key-credential.md) — efoy connectors use a truAuth API key acting as its owner.
- [`0002`](docs/adr/0002-inat-web-rspack-mf-remote.md) — the review UI is a React + Rspack module-federation remote.
- [`0003`](docs/adr/0003-single-withholding-rate.md) — a withholding receipt records one rate, not line items.
- [`0004`](docs/adr/0004-withholding-receivable-attaches-to-invoice.md) — a withholding receivable attaches to its invoice and records the actual amount.

The domain vocabulary lives in [`CONTEXT.md`](CONTEXT.md).

---

## API surface

All `/v1/*` routes require truAuth credentials. `GET /health` is unauthenticated and checks MongoDB connectivity.

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Liveness/readiness probe |
| `GET` | `/v1/documents?status=...` | List documents, optionally filtered by status |
| `POST` | `/v1/documents` | Submit one or more files (`file`, `files`, optional `text`, `idempotencyKey`) |
| `GET` | `/v1/review/{id}` | Review payload, metadata, summary, confidence, presigned file URL |
| `GET` | `/v1/review/{id}/audit` | Full audit trail |
| `POST` | `/v1/review/{id}/correct` | Correct metadata and optionally the summary |
| `POST` | `/v1/review/{id}/change-type` | Reclassify and re-extract as another type |
| `POST` | `/v1/review/{id}/approve` | Validate required fields and enqueue dispatch |
| `POST` | `/v1/review/{id}/reject` | Reject the document |
| `POST` | `/v1/review/{id}/retry-dispatch` | Retry a failed dispatch |
| `GET` / `POST` | `/v1/document-types` | List / create document types (admin) |
| `GET` / `POST` | `/v1/connectors` | List / create connectors (admin) |
| `PUT` | `/v1/connectors/{id}` | Update a connector (admin) |
| `GET` / `PUT` | `/v1/settings` | Notification, business-context, and storage settings (admin) |

Example submission:

```bash
curl -X POST http://localhost:8000/v1/documents \
  -H "X-Api-Key: $TRUAUTH_API_KEY" \
  -F "file=@invoice.pdf" \
  -F "idempotencyKey=invoice-2026-001"
```

The response includes the document id, human-readable document number, and initial status. The same idempotency key replays the existing document instead of creating a duplicate.

Interactive OpenAPI docs are available at `/docs`.

---

## Repository layout

```text
src/inat/
  api/             FastAPI routers: documents, review, connectors, types, settings, health
  domain.py        Built-in document types and field definitions
  schemas.py       Runtime Pydantic model compilation for document types
  intake.py        Upload validation, storage, idempotency, queueing
  extract.py       Native PDF text and cloud OCR
  understanding.py Classification, metadata extraction, summaries, notifications
  dispatch.py      Connector resolution, payload adaptation, retries, audit
  connectors.py    Connector records and contracts
  storage.py       S3-compatible storage with per-tenant resolution
  tenancy.py       Tenant provisioning, per-org databases, document counters
  settings.py      Business context, notification channels, storage settings
  truauth.py       truAuth session/API-key validation
  tasks.py         Taskiq task definitions
  worker.py        Taskiq worker entry point
  main.py          FastAPI application factory

web/
  src/review/      Review queue and per-document review UI
  src/admin/       Connectors, document types, settings, audit lookup
  Caddyfile        Development and production reverse-proxy examples

docs/adr/          Architecture decision records
tests/             Unit and integration tests
scripts/dev.sh     One-command local stack
```

The web app is two independent React module-federation remotes (`inat_review` and `inat_admin`) built with Rspack and daisyUI/Tailwind. They can run standalone or be consumed by a future truwrk host.

---

## Local development

### Prerequisites

- Python 3.12+ and [`uv`](https://docs.astral.sh/uv/)
- Node.js 22+ and `pnpm` 10+
- Docker with Compose
- A truAuth environment for authenticated requests (or a valid truAuth API key)
- An OpenRouter API key for real AI processing

### Start the stack

```bash
cp .env.example .env
```

Point local settings at the Docker Compose host ports and use the in-process broker:

```dotenv
INAT_MONGO_URI=mongodb://localhost:27019
INAT_REDIS_URL=redis://localhost:6380
INAT_TASKIQ_BROKER=memory
INAT_OPENROUTER_API_KEY=...
INAT_AUTH_API_URL=https://iam.truwrk.lo
INAT_AUTH_URL=https://iam.truwrk.lo
```

Then:

```bash
docker compose up -d

uv sync
(cd web && pnpm install)

./scripts/dev.sh
```

`scripts/dev.sh` starts:

| Process | URL |
| --- | --- |
| FastAPI (reload) | `http://localhost:8000` |
| Review remote | `http://localhost:8093/review/` |
| Admin remote | `http://localhost:8094/admin/` |

Infrastructure started by `docker compose`:

| Service | Host port |
| --- | --- |
| MongoDB | `27019` |
| Redis | `6380` |
| RustFS S3 API | `9000` |
| RustFS console | `9001` |

Local development mirrors the production storage contract with S3-compatible infrastructure: **RustFS replaces Amazon S3**, and the OpenRouter vision adapter stands in for Amazon Textract. The application code uses the same S3 API in both cases.

Create the `documents` bucket in the RustFS console (or with any S3 client) before uploading. Platform storage credentials default to `rustfsadmin` / `rustfsadmin` in development.

To run the queue asynchronously instead of in-process, set `INAT_TASKIQ_BROKER=redis` and start a worker:

```bash
uv run taskiq worker inat.worker:broker
```

The FastAPI docs are at `http://localhost:8000/docs`; `/v1/*` still requires truAuth credentials.

---

## Configuration

Configuration is read from environment variables with the `INAT_` prefix and from `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `INAT_ENV` | `dev` | Environment label reported by `/health` |
| `INAT_MONGO_URI` | `mongodb://localhost:27017` | MongoDB connection string |
| `INAT_MONGO_DB` | `inat` | System database name; tenant databases are derived from org ids |
| `INAT_REDIS_URL` | `redis://localhost:6379` | Taskiq broker URL |
| `INAT_TASKIQ_BROKER` | `redis` | `redis` for a separate worker, `memory` for in-process dev |
| `INAT_AUTH_API_URL` | `https://iam.truwrk.lo` | truAuth base URL used to validate sessions and keys |
| `INAT_AUTH_URL` | `https://iam.truwrk.com` | truAuth sign-in page; baked into the web build for 401 redirects |
| `INAT_CATCH_API_URL` | `http://localhost:3001` | Catch notification API |
| `INAT_CATCH_API_KEY` | empty | Catch API key |
| `INAT_OPENROUTER_API_KEY` | empty | OpenRouter key; without it the LLM adapter is a failing stub |
| `INAT_OPENROUTER_MODEL` | `google/gemini-2.5-flash` | Model used for OCR, extraction, and summaries |
| `INAT_S3_ENDPOINT` | `localhost:9000` | Platform S3-compatible endpoint |
| `INAT_S3_ACCESS_KEY` / `INAT_S3_SECRET_KEY` | `rustfsadmin` | Platform S3 credentials |
| `INAT_S3_SECURE` | `false` | Use HTTPS for S3 |
| `INAT_DEFAULT_STORAGE_BUCKET` | `documents` | Default bucket; must already exist |
| `INAT_MAX_FILE_SIZE_BYTES` | `26214400` (25 MB) | Per-file upload limit |
| `INAT_REVIEW_BASE_URL` | `http://localhost:8000` | Base URL used in notification action links |
| `INAT_DISPATCH_MAX_ATTEMPTS` | `5` | Delivery attempts per connector |
| `INAT_DISPATCH_RETRY_BASE_SECONDS` | `60` | Base for exponential dispatch backoff |

`INAT_AUTH_URL` is a build-time variable for the web image, not a backend setting. Pass it as the `INAT_AUTH_URL` build arg to the web Docker build.

For production Amazon S3, set `INAT_S3_ENDPOINT` to the regional endpoint (for example `s3.eu-central-1.amazonaws.com`), set `INAT_S3_SECURE=true`, and provide credentials scoped to the document bucket. The GuardDuty malware-protection plan and Textract access are configured in AWS and are not `INAT_*` settings.

---

## Deployment

### Production topology

```mermaid
flowchart TB
  Internet["Internet"] --> Caddy["Caddy on the host<br/>in.truwrk.com"]

  subgraph Compose["inat Compose project"]
    API["api :8000<br/>published as :8010"]
    Worker["worker<br/>taskiq worker"]
    Web["web (nginx) :80<br/>published as :8084"]
    MDB[("MongoDB<br/>mongo_data")]
    RDS[("Redis<br/>redis_data")]
  end

  subgraph AWS["AWS managed services"]
    S3[("Amazon S3<br/>document bucket")]
    GD["Amazon GuardDuty<br/>Malware Protection for S3"]
    TX["Amazon Textract"]
    GD -.->|"scans new objects"| S3
  end

  Caddy -->|"/v1/*"| API
  Caddy -->|"everything else"| Web
  API --> MDB
  API --> RDS
  API --> S3
  Worker --> MDB
  Worker --> RDS
  Worker --> S3
  Worker --> TX
  API --> TruAuth["truAuth"]
  Worker --> OpenRouter["OpenRouter"]
  Worker --> Catch["Catch"]
  Worker --> EFOY["efoy"]
```

Production runs from [`docker-compose.prod.yml`](docker-compose.prod.yml) as Compose project `inat`, deployed to `/opt/inat`:

- `api` — FastAPI/uvicorn, container port `8000`, host port `8010`
- `worker` — `taskiq worker inat.worker:broker`, same image and environment as `api`
- `web` — static review/admin remotes behind nginx, host port `8084`
- `mongo` — dedicated MongoDB 8 with a persistent volume
- `redis` — dedicated Redis 7 with a persistent volume
- **Amazon S3** — managed storage for original documents, outside Compose
- **Amazon GuardDuty Malware Protection for S3** — scans new objects in the document bucket
- **Amazon Textract** — managed OCR for scanned pages and images, outside Compose
- All Compose services join the external `truwrk` network; AWS services are reached over HTTPS

Caddy terminates TLS and routes:

```text
https://in.truwrk.com/v1/*  ->  127.0.0.1:8010   (FastAPI)
https://in.truwrk.com/*     ->  127.0.0.1:8084   (nginx: /review/, /admin/)
```

### Server prerequisites

- Docker Engine with the Compose plugin.
- A host Caddy instance (or an equivalent reverse proxy) with TLS for the public domain.
- The external Docker network `truwrk` (`docker network create truwrk` if it does not exist).
- An AWS account with an Amazon S3 document bucket, an IAM identity scoped to it, and outbound HTTPS access to AWS.
- **Amazon GuardDuty Malware Protection for S3** enabled on the document bucket.
- **Amazon Textract** enabled in the deployment's AWS account and region.
- A deployment directory at `/opt/inat`, writable by the deploy user.
- GHCR read access for the `api` and `web` images.
- Runtime values for the secrets and variables listed below, provided through the server environment or `/opt/inat/.env`.

### Connected services

| Service | Role | Authentication / contract | Configuration |
| --- | --- | --- | --- |
| **truAuth** | Identity, organization, roles; validates review UI sessions and API keys | `GET /api/auth/get-session` with cookie or `X-Api-Key` | `INAT_AUTH_API_URL`; `INAT_AUTH_URL` for web sign-in redirects |
| **Amazon S3** | Original document storage and presigned review/dispatch URLs | S3 SigV4; presigned `GET` for temporary access | `INAT_S3_*` platform defaults, optionally overridden per tenant |
| **Amazon GuardDuty Malware Protection for S3** | Automatic virus/malware scanning of new objects in the document bucket | AWS-managed protection plan; findings published through GuardDuty | AWS account and document bucket |
| **Amazon Textract** | Cloud OCR for scanned pages and images | AWS API with the deployment's IAM permissions | AWS account and region |
| **OpenRouter** | Classification, metadata extraction, and summaries | OpenAI-compatible API key; structured output via `instructor` | `INAT_OPENROUTER_API_KEY`, `INAT_OPENROUTER_MODEL` |
| **Catch** | Review and dispatch notifications | `POST /messages` with `X-API-KEY`; channels `EMAIL`, `TELEGRAM`, `SMS` | `INAT_CATCH_API_URL`, `INAT_CATCH_API_KEY` |
| **efoy** | Invoicing and expense system of record for connector delivery | Webhook `POST` with `X-Api-Key`; contracts `efoy-invoice`, `efoy-bill`, `efoy-withholding-receivable` | Per-tenant connector records in the admin UI/API |
| **MongoDB** | System data and isolated per-tenant databases | URI | `INAT_MONGO_URI`, `INAT_MONGO_DB` |
| **Redis** | Taskiq task queue in production | URI | `INAT_REDIS_URL`, `INAT_TASKIQ_BROKER=redis` |

efoy connectors use a **truAuth API key** as the connector credential. The key acts as its owner's identity, so the key must belong to the business whose efoy organization should receive the documents. Connector API keys are masked in responses and never returned in full.

The platform S3 bucket (`INAT_DEFAULT_STORAGE_BUCKET`) must exist before intake. In production this is the Amazon S3 document bucket with GuardDuty malware protection enabled. Tenants can also enable their own S3-compatible storage from the admin settings; the configuration is probed with a write/delete before being accepted.

### CI/CD

The workflow in [`.github/workflows/ci-cd.yml`](.github/workflows/ci-cd.yml) runs on pushes and pull requests to `main`:

1. **Test** — `ruff check`, `mypy`, and `pytest` with RustFS started for storage tests.
2. **Build & push** — on `main`, build the `api` and `web` images and push them to GHCR tagged with the commit SHA.
3. **Deploy** — on `main`, copy the production Compose file to `/opt/inat` on the server, pull the new images, and recreate containers.

Required repository secrets:

| Secret | Purpose |
| --- | --- |
| `SSH_HOST`, `SSH_USERNAME`, `SSH_KEY` | Deployment target |
| `INAT_OPENROUTER_API_KEY` | LLM access |
| `INAT_CATCH_API_KEY` | Notification access |
| `GITHUB_TOKEN` | GHCR login on the server (provided by Actions) |

Required repository variables:

| Variable | Example |
| --- | --- |
| `INAT_AUTH_API_URL` | `https://iam.truwrk.com` |
| `INAT_CATCH_API_URL` | `https://apis4.truwrk.com/catch` |
| `INAT_REVIEW_BASE_URL` | `https://in.truwrk.com` |

### Operations notes

- **Health:** `GET /health` returns `ok` only when MongoDB responds. It does not probe Redis, S3, or external services.
- **Dispatch retries:** transient failures (5xx, 408, 429, network errors) are retried with exponential backoff up to `INAT_DISPATCH_MAX_ATTEMPTS`. Other 4xx responses are treated as permanent rejections, because retrying the same payload cannot change the outcome.
- **Stale dispatches:** a document left in `Dispatching` by a restart is re-enqueued at API startup once it is older than the longest possible retry window.
- **Storage changes:** changing a tenant's storage configuration does not migrate existing objects. Old documents keep their original object references and become unreadable if the old storage is removed.
- **Secrets:** connector API keys, storage credentials, and LLM keys are server-side only. Connector responses expose a masked key.
- **Storage credentials:** the `rustfsadmin` values in the Compose file are development fallbacks for RustFS. Set `INAT_S3_ENDPOINT`, `INAT_S3_ACCESS_KEY`, and `INAT_S3_SECRET_KEY` to the production Amazon S3 endpoint and an IAM identity scoped to the document bucket.
- **Malware scanning:** GuardDuty scans new S3 objects asynchronously after upload and reports findings; it does not automatically delete a flagged object. Monitor findings and apply the quarantine or removal policy required by the deployment.
- **OCR:** production OCR runs in Amazon Textract, so there is no OCR engine or language pack to maintain on the application host.
- **Rollback:** deploy a previous image tag without rebuilding:

  ```bash
  cd /opt/inat
  export IMAGE_TAG=<previous-sha>
  docker compose pull
  docker compose up -d --remove-orphans --no-build
  ```

---

## Testing and quality

```bash
uv run ruff check .
uv run mypy
docker compose up -d rustfs   # storage tests need a live S3-compatible endpoint
uv run pytest -q
```

The suite covers intake and idempotency, extraction, classification and metadata handling, review actions and corrections, dispatch and connector payload contracts, tenancy isolation, storage resolution, settings, notifications, truAuth validation, business context, and withholding behavior.

---

## Status

`in@` is at version `0.1.0` and under active development. The backend is a Python 3.12 FastAPI service; the review and admin surfaces are independent React remotes. The first production connector integration is efoy, with withholding payables intentionally capture-only until their claim lifecycle is designed.
