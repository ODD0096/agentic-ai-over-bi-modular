# Quick start — Agentic AI over BI on your laptop

The same steps as the [README](../README.md#quick-start), with more detail. Docker Compose is the supported way.

## 1. Prerequisites

- macOS (Intel or Apple Silicon) or Linux
- Docker Desktop, or Docker Engine with the Compose v2 plugin (`docker compose version`)
- Docker resources: **8 GB memory** or more, about **15 GB** free disk
- git, and free ports on 127.0.0.1: 3000, 3001, 3002, 5050, 1234 and `POSTGRES_PORT` (5432 by default)

No Python or Node is needed on the host: the demo data is generated inside the backend container.

## 2. Clone and configure

```bash
git clone https://github.com/ayoubse/Agentic-AI-over-BI.git
cd Agentic-AI-over-BI
cp .env.example .env
```

Leave the empty passwords and `AUTH_SECRET` empty: `start-demo.sh` fills them with random values the first time and
fills `CONNECTION_STRINGS` with the two demo databases. If you already run Postgres on 5432, set `POSTGRES_PORT=55432`.

## 3. A model (for the AI features)

Without a model you still get the dashboards, your own dashboards (library and forecast tiles), PowerPoint export,
weekly reports, the catalog listing and the whole prediction flow with targets defined by hand. The AI chat,
suggested questions, AI tiles, prediction discovery, the semantic compilation and the bank's AI insights and decks
need a chat model **and** an embedding model.

How the code reaches a model (`auto_ontology/utils/llm_invoke.py`, `auto_ontology/utils/model_config.py`):

- four triplets `<PREFIX>_ENDPOINT` / `<PREFIX>_API_KEY` / `<PREFIX>_MODEL` for `REASONING`, `NON_REASONING`,
  `EMBED`, `RERANK`; any unset field falls back to `DEFAULT_MODELS_<FIELD>`;
- a model name starting with `openai/` (or `azure/`, `aws/`) is called through an OpenAI-compatible client, and the
  name is sent **as is, prefix included**; any other name goes through the NVIDIA client;
- `SLIDES_MODEL` and `INSIGHTS_MODEL` (bank insights and decks) run on the reasoning endpoint;
- the vector store has 2048-dimension columns, so the embedding model must return 2048 dimensions.

### Option A — NVIDIA API catalog (simplest)

Get a free key at <https://build.nvidia.com> and set **one** line in `.env`:

```bash
DEFAULT_MODELS_API_KEY=nvapi-...
```

The endpoints and model names in `.env.example` are the upstream defaults for chat, embeddings (2048 dims) and
reranking. Free keys are rate-limited; if you see HTTP 429/503, set `LLM_MAX_INFLIGHT=2`.

### Option B — an OpenAI-compatible chat endpoint (OpenAI, Anthropic, OpenRouter, local)

Keep the NVIDIA key for embeddings and reranking (`EMBED_API_KEY`, `RERANK_API_KEY` = your `nvapi-` key, or put it in
`DEFAULT_MODELS_API_KEY`), and point the chat triplets elsewhere. Because the model name is sent with its `openai/`
prefix, use an endpoint that accepts such names:

- **OpenRouter** (its ids already look like `openai/...`):

  ```bash
  REASONING_ENDPOINT=https://openrouter.ai/api/v1
  REASONING_API_KEY=sk-or-...
  REASONING_MODEL=openai/gpt-4.1
  NON_REASONING_ENDPOINT=https://openrouter.ai/api/v1
  NON_REASONING_API_KEY=sk-or-...
  NON_REASONING_MODEL=openai/gpt-4.1-mini
  SLIDES_MODEL=openai/gpt-4.1
  INSIGHTS_MODEL=openai/gpt-4.1
  ```

- **Anthropic or OpenAI keys** through a [LiteLLM proxy](https://docs.litellm.ai/docs/proxy/quick_start) on your
  laptop, with aliases that start with `openai/` (e.g. `model_name: openai/claude` →
  `litellm_params: {model: anthropic/<a Claude model>, api_key: os.environ/ANTHROPIC_API_KEY}`). From inside Docker
  the proxy is `http://host.docker.internal:4000/v1` (on Linux add `extra_hosts: ["host.docker.internal:host-gateway"]`
  to the `auto-ontology` and `ingestion-service` services). Then `REASONING_ENDPOINT=http://host.docker.internal:4000/v1`,
  `REASONING_MODEL=openai/claude`, the same for `NON_REASONING_*`, `SLIDES_MODEL`, `INSIGHTS_MODEL`, and the proxy's
  key in the `*_API_KEY` fields.
- A local server (vLLM, Ollama's OpenAI API) works the same way if it serves a model under an `openai/...` name; set
  any non-empty `*_API_KEY`.

The owner of this repository runs a private "Claude CLI proxy" on `127.0.0.1:8787` (model names `openai/sonnet-cli`,
`openai/opus-cli`, local `bge-small` embeddings padded to 2048). It is not part of this repository; the chat box's
model list, AI deck agents and speech-to-text use it and simply say "not reachable" without it.

After changing model settings on a running stack: `docker compose up -d` (recreates the containers with the new
`.env`), then `./scripts/start-demo.sh` (re-ingests, so the catalog is embedded with the new model, and starts the
semantic compilation).

## 4. Start

```bash
./scripts/start-demo.sh
```

Steps, each skipped when already done:

1. checks Docker and Compose; creates `.env`; fills empty passwords, `AUTH_SECRET` and `CONNECTION_STRINGS`;
   refuses to start when `POSTGRES_PORT` is taken by something else;
2. `docker compose up -d --build` and waits until `postgres`, `auto-ontology` and `auto-ontology-frontend` are healthy
   (first build: 10–20 minutes);
3. **bank data**: creates `mena_ecl`, runs `dev_tools/gen_mena_ecl.py` in the backend container, loads it through the
   Postgres container, and extends it to Nov 2026 with `dev_tools/extend_mena_ecl.py`;
4. **Azirra data**: `dev_tools/gen_azirra_energy.py --profile medium --reset` in the backend container (a few minutes);
5. **accounts and organisations** (`scripts/demo_setup.py`, in the backend container): signs in as the bootstrap admin
   (created by the frontend from `AUTO_ONTOLOGY_ADMIN_*`), creates the people from `AZIRRA_*` / `SAHRA_*` through the
   app's admin API (or re-syncs their passwords), assigns each to their organisation
   (`PUT /api/tenancy/assignments/{user}`), gives the Sahra validator and approver their prediction roles;
6. **catalog**: asks the ingestion service to ingest both databases (`POST /ingest`), waits until their tables are in
   the catalog, and starts a semantic compilation when a model is configured (it runs in the background, minutes);
7. **predictions**: `dev_tools/seed_azirra_predict.py` (only when Azirra has none yet). Discovery uses the model; without
   one it is skipped and the four targets are defined by hand, the rest (experiments, validation, approval,
   forecasts, widgets) is statistics and runs anyway.

`./scripts/start-demo.sh --fresh` regenerates both demo databases and re-seeds the predictions.

**Keeping the semantic layer current.** With *Settings → Semantic compilation* switched on, the ingestion service
compiles every connection when it starts and again 24 hours after each pass. Two things keep the Terms current in
between:

- a **new connection** is compiled straight after its ingest, not at the next scheduled pass;
- a **table whose columns changed** is brought in line on every pass (`auto_ontology/semantic/refresh.py`): a new
  column gets an attribute on the table's Term (foreign keys are linked, not described), and an attribute whose column
  was dropped is removed with its embedding, unless someone certified it. `catalog_table.compiled_columns` holds the
  columns as last compiled; the first pass records it without changing anything. The Term's own name and description
  are never rewritten here; *Reset* rebuilds a Term from scratch.

## 5. Use it

Open <http://localhost:3000>, pick an account under **Quick sign-in** (passwords are in your `.env`).

- `azirra.demo.admin@demo.example` — Agentic AI over BI: Home/chat, Dashboards (six curated + your own), Export →
  PowerPoint or Weekly report, Reports, Forecasts and the prediction Admin.
- Leena Haddad / Maya Fares / Hala Nasser — the business owner, validator and approver in the prediction workflow.
- The administrator — Sahra Gulf Bank's credit-risk workspace (ECL Narrator).

Try: *Why did profitability weaken in Eastern Operations despite stable production?* (Aug–Oct 2026 vs May–Jul 2026).

## 6. Stop and reset

| Command | Effect |
|---|---|
| `./scripts/stop-demo.sh` | `docker compose stop`; data stays |
| `./scripts/start-demo.sh` | start again |
| `./scripts/reset-demo.sh` | `docker compose down -v` (all databases, accounts, predictions) and start from scratch; asks first (`--yes` to skip, `--wipe-only` to not restart). `.env` is kept |

## 7. Troubleshooting

See the [README](../README.md#troubleshooting): ports (a local Postgres on 5432 → `POSTGRES_PORT=55432`), Docker memory,
Apple Silicon, model errors. Logs: `docker compose logs -f auto-ontology ingestion-service auto-ontology-frontend`.
