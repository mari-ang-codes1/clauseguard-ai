# ClauseGuard

ClauseGuard is a contract risk workspace for corporate NDAs, SaaS agreements, and supplier contracts. Users upload a PDF or queue a sample SaaS agreement. The dashboard follows the audit, summarizes contract health and upcoming expirations, and exports completed findings as Markdown or JSON.

## Container architecture

```mermaid
flowchart LR
    Browser["Browser"] -->|"SPA and /api requests"| Frontend
    subgraph Compose["Docker Compose"]
        Frontend["frontend · Nginx + React SPA"] -->|"Reverse proxy"| API["backend · FastAPI"]
        API -->|"Users and contracts"| DB["db · PostgreSQL 16"]
        API -->|"Publish contracts.process"| Redis["redis · Redis 7"]
        Redis -->|"Deliver and redeliver jobs"| Worker["worker · Celery"]
        API -->|"Write and delete PDFs"| Uploads[("Shared upload volume")]
        Uploads -->|"Read PDFs"| Worker
        Worker -->|"Persist status and audit results"| DB
    end
    Worker -->|"Extracted text and audit schema"| OpenAI["OpenAI Structured Outputs"]
```

FastAPI authenticates requests with expiring bearer JWTs and scopes contract queries and aggregate metrics to the authenticated owner. Passwords are hashed with bcrypt. PostgreSQL stores the authoritative contract state and audit data. Redis transports the Celery jobs, and the worker and API use the same absolute upload path. SQLite is available for local development and tests.

The worker extracts embedded PDF text with pypdf and requests a structured audit. Pydantic validates the response, including the 0–100 health score, and the analyzer checks each quoted clause against the extracted text after normalizing whitespace. The audit records contract type, parties, expiration date, economic value, overall risk, findings, and suggested wording. Extracted contract text is sent to OpenAI. The application supplies `store=False` on the request.

## Asynchronous audit flow

```mermaid
sequenceDiagram
    actor User
    participant API as FastAPI
    participant Storage as Shared PDF volume
    participant DB as PostgreSQL
    participant Queue as Redis
    participant Worker as Celery worker
    participant AI as OpenAI

    User->>API: Upload PDF or request a demo
    API->>Storage: Write uploaded or generated PDF
    API->>DB: Commit contract as PENDING
    API->>Queue: Publish contract ID and expected file path
    alt Dispatch confirmed
        API-->>User: 202 with contract_id and job_id
        Queue->>Worker: Deliver task
        Worker->>DB: Claim matching active contract as PROCESSING
        Worker->>Storage: Read PDF and extract text
        opt PDF contains extractable text
            Worker->>AI: Request structured audit
            AI-->>Worker: Parsed response or error
        end
        alt Valid audit
            Worker->>DB: Save audit and mark COMPLETED
        else Retryable audit error with attempts remaining
            Worker->>Queue: Reschedule with backoff
        else Permanent error or retries exhausted
            Worker->>DB: Mark FAILED with an error message
        end
        User->>API: Poll contract state
        API-->>User: Current state and available audit
    else Dispatch could not be confirmed
        API->>DB: Mark FAILED if still pending
        API-->>User: 503 with contract_id
    end
```

Celery schedules up to three retries after the initial attempt, with delays of 5, 10, and 20 seconds. Corrupt, encrypted, image-only, and otherwise textless PDFs fail before analysis. The demo uses the same PDF extraction path as an upload. The frontend polls while it observes queued or processing work, and reports become available when the audit completes.

## Deploy with Docker Compose

Use Docker Engine with BuildKit and Docker Compose v2.23.1 or newer. This checkout contains the application sources. Save the following example as `docker-compose.yml` at the repository root. It builds both application images inline and keeps PostgreSQL, Redis, and uploaded PDFs on named volumes. The frontend proxies browser requests to the API over the Compose network. [Compose build syntax](https://docs.docker.com/reference/compose-file/build/#dockerfile_inline) · [Compose health-based startup](https://docs.docker.com/compose/how-tos/startup-order/)

```yaml
services:
  db:
    image: postgres:16-alpine
    environment:
      POSTGRES_DB: clauseguard
      POSTGRES_USER: clauseguard
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}
    volumes:
      - db-data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD", "pg_isready", "-U", "clauseguard", "-d", "clauseguard"]
      interval: 5s
      timeout: 3s
      retries: 15

  redis:
    image: redis:7-alpine
    command: ["redis-server", "--appendonly", "yes"]
    volumes:
      - redis-data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 15

  backend:
    build: &backend-build
      context: ./backend
      dockerfile_inline: |
        FROM python:3.12-slim
        WORKDIR /app
        COPY pyproject.toml ./
        COPY app ./app
        RUN pip install --no-cache-dir .
    environment:
      <<: &runtime
        DATABASE_URL: postgresql+psycopg2://clauseguard:${POSTGRES_PASSWORD:?Set POSTGRES_PASSWORD in .env}@db:5432/clauseguard
        REDIS_URL: redis://redis:6379/0
        UPLOAD_DIR: /data/uploads
      JWT_SECRET_KEY: ${JWT_SECRET_KEY:?Set JWT_SECRET_KEY in .env}
      ACCESS_TOKEN_EXPIRE_MINUTES: "${ACCESS_TOKEN_EXPIRE_MINUTES:-30}"
    command: ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
    ports:
      - "127.0.0.1:8000:8000"
    volumes:
      - uploads:/data/uploads
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/openapi.json', timeout=3).close()"]
      interval: 10s
      timeout: 5s
      retries: 10

  worker:
    build: *backend-build
    environment:
      <<: *runtime
      OPENAI_API_KEY: ${OPENAI_API_KEY:?Set OPENAI_API_KEY in .env}
      OPENAI_MODEL: ${OPENAI_MODEL:-gpt-4o-mini}
    command: ["celery", "-A", "app.workers.celery_app:celery_app", "worker", "--loglevel=INFO", "--concurrency=2", "--hostname=audit@worker"]
    volumes:
      - uploads:/data/uploads
    depends_on:
      backend:
        condition: service_healthy
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "celery", "-A", "app.workers.celery_app:celery_app", "inspect", "ping", "--destination=audit@worker", "--timeout=5"]
      interval: 15s
      timeout: 10s
      retries: 5

  frontend:
    build:
      context: ./frontend
      dockerfile_inline: |
        FROM node:22-alpine AS build
        WORKDIR /app
        COPY package.json package-lock.json ./
        RUN npm ci
        COPY index.html tsconfig.json vite.config.ts ./
        COPY src ./src
        ENV VITE_API_URL=/api
        RUN npm run build

        FROM nginx:alpine
        COPY --from=build /app/dist /usr/share/nginx/html
        RUN printf '%s\n' 'server { listen 80; root /usr/share/nginx/html; client_max_body_size 21m; location /api/ { proxy_pass http://backend:8000; } location / { try_files $$uri $$uri/ /index.html; } }' > /etc/nginx/conf.d/default.conf
    ports:
      - "127.0.0.1:5173:80"
    depends_on:
      backend:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "wget", "-q", "-O", "/dev/null", "http://127.0.0.1/"]
      interval: 10s
      timeout: 3s
      retries: 5

volumes:
  db-data:
  redis-data:
  uploads:
```

1. Copy `.env.example` to `.env` and set `JWT_SECRET_KEY`, `OPENAI_API_KEY`, and `POSTGRES_PASSWORD`. Generate the JWT key and database password independently with `openssl rand -hex 32`. The hexadecimal database password can be embedded directly in the database URL. Compose supplies the container database URL, Redis URL, and upload path.
2. Run `docker compose config --quiet`, then `docker compose up --build --wait`.
3. Open [the frontend](http://localhost:5173), register, and run the demo. Swagger UI is at [localhost:8000/docs](http://localhost:8000/docs). The demo uses the configured OpenAI account.
4. Use `docker compose ps` and `docker compose logs -f backend worker` to inspect startup and audit processing. Run `docker compose down` to stop the stack and retain its volumes.

FastAPI initializes missing tables on startup. The worker waits for the API to become healthy before opening the queue. This example targets a single host with one worker service and loopback-bound ports. For remote access, serve the frontend through an HTTPS reverse proxy. Back up both the database and the upload volume to preserve audit records and their source documents.

## API reference

All endpoints use the `/api` prefix. Protected routes require `Authorization: Bearer <access_token>`. An expired or invalid token returns `401`. Access to a contract owned by another account returns `404`.

| Method and path | Input | Success |
| --- | --- | --- |
| `POST /api/auth/register` | JSON `email` and `password`. Passwords are 8–72 UTF-8 bytes. | `201` with user profile |
| `POST /api/auth/login` | URL-encoded `username` (email) and `password` | `200` with `access_token` and `token_type` |
| `GET /api/auth/me` | Bearer token | `200` with user profile |
| `POST /api/contracts/upload` | Multipart field `file`, PDF up to 20 MiB | `202` with `contract_id`, `job_id`, and `status` |
| `POST /api/contracts/demo` | Empty body | `202` with the same job fields |
| `GET /api/contracts` | Optional `status`, `risk_level`, filename search `q`, `page` (default 1), and `page_size` (default 20, maximum 100) | `200` with `items`, `total`, `page`, and `page_size` |
| `GET /api/contracts/{id}` | Contract ID from the submission or list | `200` with status, audit data, and any processing error |
| `GET /api/contracts/{id}/report` | Optional `format=markdown` (default) or `format=json` | `200` attachment for a completed audit |
| `DELETE /api/contracts/{id}` | Contract ID | `204` |
| `GET /api/dashboard/metrics` | Bearer token | `200` with totals, average health score, risk distribution, expirations, and processing rate |

Statuses are `PENDING`, `PROCESSING`, `COMPLETED`, and `FAILED`. Risk levels are `LOW`, `MEDIUM`, `HIGH`, and `CRITICAL`. Poll the contract ID for progress. Duplicate registrations and unavailable reports return `409`. Oversized uploads return `413`, non-PDF uploads return `415`, and dispatch failures return `503`. Upcoming expirations include completed contracts ending in the next 30 days, including today. Processing rate is the percentage of owned contracts with a final status, whether completed or failed.

## Tests and local development

From the repository root, create a Python 3.11+ virtual environment and install the backend development extras.

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e './backend[dev]'
python -m pytest -q backend/tests
ruff check backend
```

The tests use temporary SQLite databases and files. They exercise registration and login, expired tokens, tenant isolation, uploads and queue failures, demo submission through the worker, PDF extraction, audit validation, retries, and report export. Celery publication and OpenAI responses are mocked. Worker tasks execute in-process. The suite needs neither Redis nor an OpenAI key.

For the frontend, use a supported Node version from `frontend/package.json`.

```bash
npm ci --prefix frontend
npm test --prefix frontend
npm run build --prefix frontend
npm run dev --prefix frontend
```

The Vite development server defaults to the API at `http://localhost:8000/api`. Use `frontend/.env.example` to configure a different API URL and set `CORS_ORIGINS` in the backend environment when serving the development app from another origin.
