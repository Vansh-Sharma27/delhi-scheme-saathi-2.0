# Delhi Scheme Saathi

A voice-first Hindi chatbot that helps Delhi residents discover and apply for government welfare schemes. The bot provides personalized scheme recommendations based on user profiles, document procurement guidance, and rejection prevention tips.

## Provenance

This repository is a fresh import of the hackathon project `delhi-scheme-saathi` at commit `549aec5` (tag `pre-modular-monolith`). The first commit in this repository's history is an unmodified, byte-identical import of that source — verified by comparing git index entries. No prior history was carried over: the 35 commits predating this project remain public at [github.com/Vansh-Sharma27/delhi-scheme-saathi](https://github.com/Vansh-Sharma27/delhi-scheme-saathi).

## Features

- **Conversational Interface**: Natural Hindi/English/Hinglish conversations via Telegram
- **Life Event Detection**: Automatically identifies user situations (housing, health crisis, widowhood, etc.)
- **Smart Scheme Matching**: 3-stage hybrid search combining SQL filters and semantic vector similarity
- **Profile Extraction**: Extracts age, income, category, and other details from natural conversation
- **Document Guidance**: Shows which documents are needed and how to obtain them
- **Rejection Prevention**: Proactive warnings about common application mistakes

## What This Bot Can Do

For a short bilingual note for judges and demo reviewers, see [docs/WHAT_THIS_BOT_CAN_DO.md](docs/WHAT_THIS_BOT_CAN_DO.md).
In Telegram, try `/help` first. The bot now also exposes `/start`, `/help`, and `/language` in the Telegram command menu when commands are synced.

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | Python 3.11, FastAPI |
| Database | PostgreSQL 16 + pgvector |
| LLM | Grok (xAI) via OpenAI-compatible API; AWS Bedrock (Nova) when `USE_BEDROCK=true` |
| Embeddings | Jina AI (`jina-embeddings-v3`) primary, Voyage AI (`voyage-multilingual-2`, 1024-dim) fallback |
| Voice | Sarvam AI primary, Bhashini fallback |
| Messaging | Telegram Bot API |
| Containerization | Docker, Docker Compose |

## Project Structure

```
delhi-scheme-saathi-2.0/
├── src/
│   └── dss/
│       ├── domain/         # Profiles, schemes, conversations, eligibility
│       ├── application/    # Conversation, matching, guidance, AI policy; shared ports
│       ├── infrastructure/ # Database, sessions, queues, AI, embeddings, speech
│       ├── interfaces/     # HTTP routes and Telegram text/voice handling
│       ├── bootstrap/      # Composition root and four-surface resource ownership
│       ├── observability/  # Usage telemetry and credential redaction
│       └── settings.py     # Shared settings; explicit storage and private-RDS options
├── data/                # Seed data (schemes, documents, offices)
├── scripts/             # Database seeding and utilities
├── tests/               # Unit and integration tests
└── docs/                # Documentation
```

## Quick Start

### Prerequisites

- Docker and Docker Compose
- API keys for xAI (Grok), Telegram, and at least one embedding provider. The embedding-generation script currently requires `VOYAGE_API_KEY`, even when Jina handles the request.

### Setup

1. Clone and configure environment:
```bash
cp .env.example .env
# Edit .env with your API keys
```

2. Start services:
```bash
docker compose up -d
```

On a fresh local volume, the app container now auto-seeds the bundled scheme data during startup.

3. Verify health:
```bash
curl http://localhost:8000/health
# {"status":"ok","database":"connected","schemes_count":5}
```

4. Generate embeddings (first time only):
```bash
docker exec -it dss-app python3 scripts/generate_embeddings.py
```

See [docs/QUICKSTART.md](docs/QUICKSTART.md) for detailed setup instructions.

To run the canonical app directly in Bash from the repository root with dependencies installed and the Compose database running:

```bash
DATABASE_URL=postgresql://postgres:postgres@localhost:5434/delhi_scheme_saathi uvicorn src.dss.bootstrap.api:app --host 0.0.0.0 --port 8000
```

Stop the Compose app first (`docker compose stop app`) if it is using port 8000. The container launcher uses the same app target after its seed-data check.

## API Endpoints

| Endpoint | Description |
|----------|-------------|
| `GET /health` | Health check with database status |
| `GET /api/schemes` | List schemes, filter by life event |
| `GET /api/scheme/{id}` | Full scheme details with documents |
| `GET /api/document/{id}` | Document procurement guide |
| `GET /api/csc/nearest` | Nearest government offices |
| `GET /api/life-events` | List of life event categories |
| `POST /api/chat` | Direct chat endpoint (for testing); sessions are namespaced separately from Telegram |
| `POST /webhook/telegram` | Telegram webhook handler |

See [docs/API.md](docs/API.md) for complete API documentation.

## Architecture

The SVGs below show historical pre-Phase-6 paths. Current package ownership, four-surface lifecycles, and AWS deployment details are in [the architecture guide](docs/ARCHITECTURE.md).

![System architecture: Telegram and API ingress, conversation control, session storage, AI, scheme retrieval, and domain eligibility evaluation](docs/diagrams/architecture.svg)

See [the architecture guide](docs/ARCHITECTURE.md) for all nine diagrams, viewable directly on GitHub, and [the FSM reference](docs/diagrams/state-transitions.md) for every allowed transition. Click a diagram to open its full-size SVG. Editable JSON sources are kept alongside the SVGs in `docs/diagrams/`.

The system uses a 10-state finite state machine (FSM) to manage conversation flow:

```
GREETING → SITUATION_UNDERSTANDING → PROFILE_COLLECTION → SCHEME_MATCHING
         → SCHEME_PRESENTATION → SCHEME_DETAILS → CSC_HANDOFF
```

From `SCHEME_DETAILS` the user can move freely between the four per-scheme
views — `SCHEME_DETAILS`, `DOCUMENT_GUIDANCE`, `REJECTION_WARNINGS` and
`APPLICATION_HELP` — or back to the scheme list.

Scheme matching retrieves SQL-filtered candidates in vector-similarity order, or benefit-amount order when embeddings are unavailable. It then evaluates eligibility, filters topic mismatches, drops candidates with any failing field, ranks, and truncates. The evaluator checks age, gender, caste category, and income/income segments; other stored criteria are not evaluated yet.

Phases 4 and 5 are merged; Phase 6 is under review in [PR #8](https://github.com/Vansh-Sharma27/delhi-scheme-saathi-2.0/pull/8), which records candidate verification and remaining review gates. Legacy façades and application configurator globals are removed. The closeout adds all-task deadline tests, explicit session-store selection, private-RDS build fixes, and privacy-safe operational logging. Architecture migration completion is not applicant-release readiness.

AWS is the intended hosting platform. PostgreSQL/pgvector still stores the catalogue; DynamoDB stores sessions and working memory. The current SAM configuration provisions private RDS, VPC-connected Lambdas, NAT, Secrets Manager, and SQS. Its **current trial settings deliberately delete database data on teardown/replacement and retain no backups**; they are unsuitable for persistent or irreplaceable data. See [AWS hosting and trial notes](docs/AWS_DEMO.md) for the VM/DatabaseUrl comparison, clean builds, costs, and data-loss warnings.

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed architecture, and
[docs/adr/](docs/adr/README.md) for the decisions behind it — what was chosen,
what was rejected, and why.

## Data

The system includes seed data for:
- 5 welfare schemes (PMAY-U Housing, Widow Pension, Health, Education Loan, Self-Employment)
- 29 documents with prerequisites and procurement guides
- 16 government offices with locations and services
- 46 rejection rules with prevention tips
- 10 life event categories

## Testing

Run the suite with pinned Python 3.11 development dependencies:
```bash
python -m pytest -q
```

Seven opt-in tests require disposable PostgreSQL and Moto services; otherwise they skip. Set `DSS_INTEGRATION_DATABASE_URL` to an initialized, seeded test database and `DSS_INTEGRATION_AWS_ENDPOINT_URL` to the Moto server before running the suite; see [the integration tests](tests/integration/). Do not point them at a real AWS account or valuable database. The legacy `scripts/rapid_redeploy.sh` uses the old deployment contract and deletes a user session; do not use it with the private-RDS template.

Test the chat API directly:
```bash
curl -X POST http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"user_id": "test", "message": "Namaste"}'
```

`user_id` here is caller-supplied and unauthenticated, so it is stored under an
`api:` prefix. A conversation started through this endpoint is therefore a
separate session from the Telegram chat with the same ID — passing a real
Telegram user ID does not open that user's session. Add `-H "X-API-Key: ..."`
when `CHAT_API_KEY` is set.

To reproduce something a real user hit, copy their session into that keyspace
and replay against the copy:
```bash
python scripts/fork_session.py show "$TELEGRAM_USER_ID"          # inspect locally; output is private
python scripts/fork_session.py fork "$TELEGRAM_USER_ID" --to repro-turn-12
```
Requires a shared session store (DynamoDB); the local in-memory store lives
inside the app process and is not reachable from a separate command.
Set `SESSION_STORE_BACKEND=dynamodb`, `SESSION_TABLE_NAME`, and AWS credentials/region to match the running application. Never commit a real session or its replay transcript.

Scan dependencies for known vulnerabilities:
```bash
python -m pip_audit -r requirements.txt
```

## Environment Variables

See `.env.example` for the full list. The ones that matter most:

| Variable | Description |
|----------|-------------|
| `DATABASE_URL` | PostgreSQL connection string |
| `DATABASE_HOST`, `DATABASE_SECRET_ARN`, `DATABASE_NAME` | Private-RDS alternative; both host and secret ARN are required and take precedence over `DATABASE_URL` |
| `SESSION_STORE_BACKEND` | `memory` locally, `dynamodb` for shared AWS sessions; omitted defaults to legacy-compatible `auto` |
| `SESSION_TABLE_NAME` | DynamoDB table used by the API, worker, and inspection scripts |
| `XAI_API_KEY` | xAI API key for Grok LLM |
| `JINA_API_KEY` | Jina AI key for embeddings (primary) |
| `VOYAGE_API_KEY` | Voyage AI key for embeddings (fallback) |
| `TELEGRAM_BOT_TOKEN` | Telegram bot token |
| `SARVAM_API_KEY` | Preferred voice provider when configured |
| `BHASHINI_API_KEY` | Voice provider selected when Sarvam is not configured (with `BHASHINI_USER_ID`, `BHASHINI_ULCA_API_KEY`) |
| `USE_BEDROCK` | `true` routes the LLM through AWS Bedrock with Grok as fallback |
| `AI_MEMORY_QUEUE_BACKEND` | `in_memory` locally, `sqs` for shared AWS queue |
| `AI_MEMORY_QUEUE_URL` | SQS queue URL for async working-memory jobs |
| `LOG_LEVEL` | Logging level (INFO, DEBUG) |

Access control — all default to open, which is intended only for local use:

| Variable | Description |
|----------|-------------|
| `TELEGRAM_WEBHOOK_SECRET` | Checked against `X-Telegram-Bot-Api-Secret-Token`. **Empty disables the check**, so `/webhook/telegram` accepts any caller |
| `CHAT_API_KEY` | Required in `X-API-Key` on `/api/chat` when set. Empty leaves the endpoint open |
| `CORS_ALLOWED_ORIGINS` | Comma-separated allowed origins |

SAM now requires and wires `TELEGRAM_WEBHOOK_SECRET` and `CHAT_API_KEY` parameters into the API Lambda. Compose still does not pass those two environment variables; setting them in the host `.env` alone does not protect that container. Add explicit environment overrides before any public exposure. Neither template changes a Telegram webhook automatically.

Configured credentials are stripped from log output by
`src/dss/observability/logging_config.py` before any handler emits a record. This matters
because the Telegram bot token is part of every Telegram request URL, and httpx
includes that URL in the exceptions the webhook handler logs.
Operational logs omit applicant identifiers, profile values, transcripts, and provider bodies. Exception logging keeps types and stack locations, not exception payloads. This does not establish external-provider retention guarantees or fix the known eligibility/concurrency limitations.

## License

MIT License
