# LLMLens

**See what your LLM is actually doing.**

LLMLens is a production-grade observability layer for LLM applications. It sits between your code and Google Gemini, recording every prompt, every response, every failure, every cost -- so you stop guessing and start *knowing* why your AI pipeline behaves the way it does.

Built with **FastAPI + Pydantic + SQLite**. Fully modular: swap the model, the prompt template, the output format -- zero code changes.

---

## Table of Contents

- [Why LLMLens Exists](#why-llmlens-exists)
- [What This Project Does](#what-this-project-does)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [File-by-File Reference](#file-by-file-reference)
- [Setup](#setup)
- [Configuration](#configuration)
- [Running the Server](#running-the-server)
- [Using the CLI Script (run.sh)](#using-the-cli-script-runsh)
- [API Endpoints](#api-endpoints)
- [Prompt Templates](#prompt-templates)
- [Output Formats](#output-formats)
- [Working with External Text Files](#working-with-external-text-files)
- [Batch Processing a Folder of Files](#batch-processing-a-folder-of-files)
- [Use Cases and Recipes](#use-cases-and-recipes)
- [Where Do I Find My Output?](#where-do-i-find-my-output)
- [Outputs and Data Files](#outputs-and-data-files)
- [Running Tests](#running-tests)
- [Model Strategy](#model-strategy)
- [Feature Toggles](#feature-toggles)
- [SQLite Query Cheat Sheet](#sqlite-query-cheat-sheet)
- [Quick Reference Cheat Sheet](#quick-reference-cheat-sheet)

---

## Why LLMLens Exists

If you've ever built something on top of an LLM, you've hit these problems:

- **"It worked yesterday, why is it broken now?"** -- You changed the prompt, the model, or nothing at all, and the output quality tanked. But you have no history to compare against.
- **"How much is this actually costing me?"** -- Token counts, model tiers, retry storms -- without logging, you're flying blind.
- **"Which prompt is better?"** -- You're A/B testing in your head. No data, no metrics, just gut feeling.
- **"It fails randomly and I don't know why."** -- Rate limits? Timeouts? Malformed output? The raw API gives you a stack trace, not insight.
- **"I need to process 200 files, not just one."** -- Copy-pasting into ChatGPT is not a pipeline.

LLMLens solves all of this with a single self-hosted backend.

### Without LLMLens vs With LLMLens

| Scenario | Without | With LLMLens |
|---|---|---|
| **Prompt debugging** | Re-run manually, eyeball the output, forget what you tried yesterday | Every prompt + response is logged with a `trace_id`. Query history, compare runs, filter by quality tag |
| **Cost tracking** | Check the Google Cloud billing dashboard days later | Token counts (input + output) logged per call, queryable per model in real time |
| **Quality monitoring** | "Looks fine to me" | Auto-tagged `good` / `bad` / `uncertain`. Aggregate quality distribution via `/metrics` |
| **Failure analysis** | `500 Internal Server Error` | Errors classified (`rate_limit`, `timeout`, `provider_error`), logged with full context, queryable at `/failures` |
| **Retries & resilience** | Your code crashes on the first 429 | Exponential backoff, auto-escalation to a stronger model, optional JSON repair |
| **Output validation** | Hope the model returns valid JSON | JSON Schema validation built in. Invalid output auto-repaired via escalation model |
| **Prompt management** | Hardcoded strings scattered across your codebase | Versioned JSON templates in `prompts/`. Change the file, restart, done |
| **Batch processing** | A `for` loop and prayers | `./run.sh batch -t summarize -d ./folder/` -- every file processed, every result saved, metrics updated |
| **Model comparison** | Run the same prompt twice, try to remember which was better | Tag runs, then `./run.sh metrics` shows latency, quality, and cost per model side by side |
| **Team collaboration** | "Hey, what prompt did you use?" | REST API serves logs, metrics, and templates. Anyone on the team can query them |

---

## What This Project Does

LLMLens is a complete pipeline -- not just an API wrapper:

1. **Accepts prompts** -- raw text, from a file, or from versioned JSON templates with variable substitution. Via REST API or the `run.sh` CLI.
2. **Calls Gemini** through a resilient adapter -- bounded retries with exponential backoff, error classification, optional auto-escalation across a fallback chain of models.
3. **Validates & formats output** -- `plain_text`, `markdown`, or `json_object` with optional JSON Schema enforcement. Invalid JSON is auto-repaired using a smarter model.
4. **Tags quality** -- heuristic classifier flags output as `good`, `bad`, or `uncertain` (empty, too short, hedge phrases).
5. **Logs everything** -- every interaction (prompt, raw output, formatted output, latency, tokens, errors, quality tag, model used, retry count) is persisted to SQLite.
6. **Exposes analytics** -- query logs, failures, and aggregated metrics (total calls, failure rate, average latency, per-model breakdown, quality distribution) through REST endpoints or direct SQL.
7. **Batch processes folders** -- point it at a directory of text files, pick a template, and get structured results for every file with a single command.

---

## Architecture

```
Client Request
      |
      v
POST /generate  (FastAPI)
      |
      v
Pydantic Validation  (GenerateRequest schema)
      |
      v
Prompt Renderer  (raw prompt or template + variables)
      |
      v
Model Registry  (resolve model_id, check allowlist)
      |
      v
Gemini Adapter  (google-genai SDK, retries, error mapping)
      |
      v
Output Format Validator  (plain_text / markdown / json_object + repair)
      |
      v
Quality Tagger  (good / bad / uncertain)
      |
      v
SQLite Logger  (full interaction record)
      |
      v
Response returned to client (GenerateResponse)
      |
      v
GET /logs, /failures, /metrics, /models, /prompts  (query layer)
```

---

## Project Structure

```
fast-api-project-with-llm/
|-- .env                          # Your Gemini API key (git-ignored)
|-- .env.example                  # Template for .env
|-- .gitignore
|-- requirements.txt              # Python dependencies
|-- run.sh                        # CLI script to operate the entire pipeline
|-- README.md                     # This file
|-- RUNBOOK.md                    # Quick operational reference
|
|-- prompts/                      # Versioned prompt templates (JSON)
|   |-- summarize_v1.json
|   |-- analyse_v1.json
|   |-- extract_v1.json
|
|-- data/                         # Created at runtime (git-ignored)
|   |-- observability.db          # SQLite database with all interaction logs
|
|-- app/                          # Application package
|   |-- __init__.py
|   |-- main.py                   # FastAPI app entrypoint + lifespan wiring
|   |
|   |-- core/
|   |   |-- config.py             # Settings (env vars, model defaults, feature flags)
|   |   |-- logging_config.py     # Stdlib logging setup
|   |
|   |-- schemas/                  # Pydantic data contracts
|   |   |-- enums.py              # ResponseFormat, InteractionStatus, QualityTag, ProviderErrorClass
|   |   |-- errors.py             # ErrorResponse schema
|   |   |-- execution.py          # ExecutionResult (adapter return type)
|   |   |-- generate.py           # GenerateRequest + GenerateResponse
|   |   |-- interaction_log.py    # InteractionLogRecord + InteractionLogRead
|   |
|   |-- services/                 # Business logic (each service does one thing)
|   |   |-- model_registry.py     # Allowlist, resolve model_id, fallback chain
|   |   |-- gemini_adapter.py     # Calls Gemini SDK, retries, error classification
|   |   |-- prompt_service.py     # Load templates, render variables, catalog
|   |   |-- output_format_service.py  # Validate plain_text/markdown/json_object
|   |   |-- quality_service.py    # Heuristic quality tagging
|   |   |-- generation_service.py # Orchestrator: prompt -> model -> format -> quality -> log
|   |
|   |-- repositories/
|   |   |-- log_repository.py     # SQLite CRUD: insert, list_logs, list_failures, metrics
|   |
|   |-- api/
|       |-- deps.py               # FastAPI dependency injection helpers
|       |-- routes.py             # All HTTP endpoints
|
|-- tests/                        # Pytest suite
    |-- conftest.py               # Shared test fixtures (TestClient, tmp DB)
    |-- test_api.py               # Endpoint tests (health, models, generate)
    |-- test_output_format.py     # OutputFormatService unit tests
    |-- test_prompt_service.py    # PromptService unit tests
    |-- test_quality.py           # QualityService unit tests
```

---

## File-by-File Reference

### Root files

| File | Purpose |
|---|---|
| `requirements.txt` | All Python dependencies with minimum versions: FastAPI, uvicorn, Pydantic, google-genai, jsonschema, python-dotenv, httpx, pytest. |
| `.env` | Holds your `GEMINI_API_KEY` (or legacy `google-api-key`). **Never committed to git.** |
| `.env.example` | Copy this to `.env` and fill in your key. Documents optional variables. |
| `run.sh` | Bash script that wraps the entire pipeline: start server, send prompts, view logs/metrics/models, run tests. |
| `RUNBOOK.md` | Short operational reference (setup, run, test commands). |

### `app/main.py`

The FastAPI application factory. Uses the `lifespan` context manager to:
- Read settings from environment / `.env`.
- Initialize the SQLite database (create table if missing).
- Instantiate every service (registry, adapter, prompt service, formatter, quality, generation orchestrator).
- Attach everything to `app.state` for dependency injection.
- Close the database connection on shutdown.

### `app/core/config.py`

Pydantic `BaseSettings` class that reads configuration from environment variables and `.env`. Key fields:

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | (required) | Google Gemini API key |
| `DATABASE_PATH` | `./data/observability.db` | Path to the SQLite file |
| `GEMINI_DEFAULT_MODEL` | `gemini-2.5-flash-lite` | Cheapest model, used by default |
| `GEMINI_FALLBACK_MODEL` | `gemini-2.5-flash` | Used when auto-escalation is on |
| `GEMINI_ESCALATION_MODEL` | `gemini-2.5-flash` | Used for JSON repair and final fallback |
| `GEMINI_MODEL_ALLOWLIST` | (empty = built-in set) | Comma-separated list of allowed model IDs |
| `GEMINI_MAX_RETRIES` | `3` | Max retry attempts per Gemini call |
| `GEMINI_RETRY_BASE_DELAY` | `0.5` | Initial backoff in seconds |
| `GEMINI_REQUEST_TIMEOUT` | `120.0` | Timeout per call in seconds |
| `ENABLE_RESPONSE_CACHE` | `False` | Cache identical prompts for short TTL |
| `RESPONSE_CACHE_TTL_SECONDS` | `60` | Cache lifetime |
| `ENABLE_AUTO_ESCALATION` | `False` | Auto-try fallback/escalation models on failure |
| `ENABLE_JSON_REPAIR` | `True` | Retry with escalation model when JSON output is invalid |
| `PROMPTS_DIR` | `prompts` | Directory containing prompt template JSON files |
| `LOG_LEVEL` | `INFO` | Python logging level |

### `app/core/logging_config.py`

Configures Python's stdlib `logging` to write structured logs to stdout. Called once during app startup.

### `app/schemas/enums.py`

String enums used throughout the system:

- **`ResponseFormat`**: `plain_text`, `markdown`, `json_object`
- **`InteractionStatus`**: `success`, `failure`
- **`QualityTag`**: `good`, `bad`, `uncertain`
- **`ProviderErrorClass`**: `none`, `rate_limit`, `timeout`, `invalid_request`, `provider_error`, `unknown`

### `app/schemas/errors.py`

`ErrorResponse` -- the structured error body returned on failures. Fields: `error_code`, `message`, `retryable`, `trace_id`, optional `detail`.

### `app/schemas/generate.py`

**`GenerateRequest`** -- what the client sends to `POST /generate`:

| Field | Type | Required | Description |
|---|---|---|---|
| `prompt` | string | One of prompt/template_id | Raw prompt text |
| `template_id` | string | One of prompt/template_id | ID of a prompt template |
| `template_version` | string | No | Template version (latest if omitted) |
| `template_variables` | object | No | Variables to inject into the template |
| `model_id` | string | No | Override the default model |
| `response_format` | enum | No | `plain_text` (default), `markdown`, `json_object` |
| `json_schema` | object | No | JSON Schema for validating `json_object` output |
| `client` | string | No | Caller identifier for log filtering |
| `session` | string | No | Session identifier |
| `tags` | list | No | Arbitrary tags stored with the log |
| `request_id` | string | No | Client-supplied correlation ID |

**`GenerateResponse`** -- what the server returns on success:

| Field | Description |
|---|---|
| `content` | The final text output |
| `parsed_json` | Parsed dict (only when `response_format=json_object`) |
| `model_used` | Which Gemini model actually ran |
| `latency_ms` | Total wall-clock time in milliseconds |
| `prompt_tokens` | Input token count (if available) |
| `completion_tokens` | Output token count (if available) |
| `quality_tag` | `good`, `bad`, or `uncertain` |
| `trace_id` | UUID for this interaction (matches the log record) |
| `template_id` | Template used (if any) |
| `template_version` | Template version used |
| `response_format` | Format that was requested |
| `format_valid` | Whether output passed format validation |
| `repair_attempted` | Whether a JSON repair call was made |
| `fallback_model_used` | Whether a fallback/escalation model was used |

### `app/schemas/execution.py`

`ExecutionResult` -- internal data returned by the Gemini adapter to the orchestrator. Carries `text`, `model_id`, `latency_ms`, token counts, error classification, and attempt count.

### `app/schemas/interaction_log.py`

- `InteractionLogRecord` -- the full data model written to SQLite (30+ fields including rendered prompt, raw output, formatted output, errors, quality tag, template info, retry metadata).
- `InteractionLogRead` -- the subset of fields returned by `GET /logs` and `GET /failures`.

### `app/services/model_registry.py`

- Maintains the set of **allowed Gemini model IDs** (from config or a built-in default set).
- `resolve_primary()` -- resolves the model from the request (or falls back to the configured default) and validates it against the allowlist.
- `fallback_chain()` -- builds the ordered list: `[primary, fallback, escalation]` for auto-escalation.

### `app/services/gemini_adapter.py`

The **single point** that calls the Gemini API via `google-genai`:
- Builds the `GenerateContentConfig` (system instruction, response MIME type, JSON schema).
- Runs bounded retries with exponential backoff on retryable errors (429 rate-limit, 5xx server errors, timeouts).
- Classifies every API error into a `ProviderErrorClass` so failures, metrics, and logs are typed.
- Returns a normalized `ExecutionResult` regardless of success or failure.

### `app/services/prompt_service.py`

- Loads versioned JSON template files from `PROMPTS_DIR` at startup.
- `render()` -- resolves a template by `template_id` (+ optional version), validates required variables, substitutes `{{variable}}` placeholders.
- `list_catalog()` -- returns all available templates with their variable keys (powers `GET /prompts`).

### `app/services/output_format_service.py`

Post-processes the raw model output based on `response_format`:
- **`plain_text`**: strips whitespace, checks non-empty.
- **`markdown`**: strips whitespace, checks non-empty.
- **`json_object`**: strips markdown fences, parses JSON, validates against optional JSON Schema. Returns `FormattedOutput` with `valid`, `parsed_json`, and `validation_error`.

### `app/services/quality_service.py`

Lightweight heuristic classifier:
- Empty or `None` output --> `bad`
- Too short (< 12 chars) --> `uncertain`
- Contains hedge phrases ("I don't know", "unable to answer", "as an AI") --> `uncertain`
- Otherwise --> `good`

### `app/services/generation_service.py`

The **orchestrator** that ties everything together for `POST /generate`:

1. Render the prompt (raw or template).
2. Resolve the model via registry.
3. Check the response cache (if enabled).
4. Call Gemini (with optional fallback chain if auto-escalation is on).
5. Validate and format the output.
6. If `json_object` failed validation and `ENABLE_JSON_REPAIR` is on, make one repair call using the escalation model.
7. Quality-tag the result.
8. Persist the full interaction record to SQLite.
9. Return `GenerateResponse` or raise `GenerationFailedError` (which the route handler maps to a 502 with `ErrorResponse`).

### `app/repositories/log_repository.py`

SQLite persistence layer:
- `init_schema()` -- creates the `interactions` table and indexes on startup.
- `insert()` -- writes a complete `InteractionLogRecord`.
- `list_logs()` -- paginated query of all interactions (newest first).
- `list_failures()` -- paginated query filtered to `status = 'failure'`.
- `metrics()` -- aggregate stats: total requests, failures, average latency, quality distribution, per-model counts, format validation failures, repair attempt count.

### `app/api/routes.py`

All HTTP endpoints (thin layer, delegates to services):
- `POST /generate` -- full generation pipeline.
- `GET /logs` -- interaction history.
- `GET /failures` -- failed interactions only.
- `GET /metrics` -- aggregate analytics.
- `GET /models` -- allowed models, defaults, feature flags.
- `GET /prompts` -- available prompt templates.
- `GET /health` -- liveness check.
- `GET /` -- service info + docs link.

### `app/api/deps.py`

FastAPI dependency injection: typed `Depends()` helpers that pull services from `app.state`.

### `tests/`

| File | What it tests |
|---|---|
| `conftest.py` | Shared `client` fixture: creates a temp SQLite DB, clears cached settings, returns a `TestClient`. |
| `test_api.py` | Health endpoint, `/models` + `/prompts` with a temp template, `/generate` with a mocked Gemini adapter (verifies response + log persistence). |
| `test_output_format.py` | JSON Schema validation, markdown fence stripping, invalid JSON detection, plain text empty check. |
| `test_prompt_service.py` | Template loading, variable rendering, provenance tracking. |
| `test_quality.py` | Empty input = `bad`, hedge phrases = `uncertain`. |

---

## Setup

```bash
cd fast-api-project-with-llm

# Create virtual environment + install dependencies
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Configure API key
cp .env.example .env
# Edit .env and add your GEMINI_API_KEY
```

Or let the script handle it:

```bash
chmod +x run.sh
./run.sh server    # auto-creates venv if missing
```

---

## Configuration

All configuration is via environment variables (or `.env` file). See the [config table above](#appcoreconfigpy) for every knob.

Minimal `.env`:

```
GEMINI_API_KEY=AIza...your-key-here
```

---

## Running the Server

```bash
# Option A: via run.sh
./run.sh server

# Option B: directly
source venv/bin/activate
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Once running, open **http://127.0.0.1:8000/docs** for the interactive Swagger UI.

---

## Using the CLI Script (run.sh)

`run.sh` is a single entry point that operates the entire pipeline from the command line.

### Syntax

```
./run.sh [ACTION] [OPTIONS]
```

### Actions

| Action | Description |
|---|---|
| `generate` | (default) Send a prompt to `/generate`, display the result |
| `batch` | Run a prompt/template over every `.txt` file in a folder |
| `server` | Start the FastAPI server with hot-reload |
| `logs` | Fetch recent interaction logs |
| `failures` | Fetch failed interactions |
| `metrics` | Fetch aggregate metrics |
| `models` | List allowed models and current defaults |
| `prompts` | List available prompt templates |
| `test` | Run the pytest suite |

### Options

| Flag | Description | Default |
|---|---|---|
| `-m, --model MODEL` | Gemini model ID to use | Server default (`gemini-2.0-flash-lite`) |
| `-p, --prompt "TEXT"` | Inline prompt text | "Explain how a CPU works in three sentences." |
| `-f, --file PATH` | Read prompt from a text file | -- |
| `-t, --template ID` | Use a prompt template by ID | -- |
| `--template-version VER` | Specific template version | Latest |
| `--template-vars JSON` | JSON object of template variables | `{}` |
| `--format FORMAT` | `plain_text`, `markdown`, `json_object` | `plain_text` |
| `--json-schema JSON` | JSON Schema string (for `json_object`) | -- |
| `--tags TAG1,TAG2` | Comma-separated tags | -- |
| `-d, --dir FOLDER` | Input folder of `.txt` files (batch mode) | -- |
| `-o, --output FOLDER` | Output folder for batch results | `batch_output/` |
| `--host HOST` | Server host | `127.0.0.1` |
| `--port PORT` | Server port | `8000` |
| `-h, --help` | Show full help with examples | -- |

### Examples

```bash
# Show full help with all flags and examples
./run.sh --help

# Start the server (Tab 1)
./run.sh server

# --- In a second terminal (Tab 2) ---

# Generate with the default prompt and default model
./run.sh generate

# Generate with a specific model and inline prompt
./run.sh generate -m gemini-2.5-flash -p "What is quantum computing?"

# Generate from a text file (file content = prompt)
echo "Summarize the history of the internet." > my_prompt.txt
./run.sh generate -f my_prompt.txt

# Use a template (text injected into the template)
./run.sh generate -t summarize --template-vars '{"text":"FastAPI is a modern Python web framework for building APIs."}'

# Analyse a file using a template
./run.sh generate -t analyse --template-vars "{\"text\":\"$(cat feedback.txt)\"}"

# Request structured JSON output
./run.sh generate -p "List 3 programming languages with their year of creation" --format json_object

# Request JSON with schema validation
./run.sh generate -p "Give me info about Python" --format json_object \
  --json-schema '{"type":"object","properties":{"name":{"type":"string"},"year":{"type":"integer"}},"required":["name","year"]}'

# Tag an interaction for later filtering
./run.sh generate -p "Explain REST APIs" --tags "demo,rest"

# Batch: run a template over every .txt file in a folder
./run.sh batch -t summarize -d ./my_texts/ -o ./summaries/

# Batch: analyse every file with a specific model
./run.sh batch -t analyse -d ./feedback/ -o ./analysis/ -m gemini-2.5-flash

# Batch: raw prompt prepended to each file's content
./run.sh batch -d ./docs/ -p "List the three most important points from this text:"

# Check metrics after several calls
./run.sh metrics

# View all logs
./run.sh logs

# View only failed interactions
./run.sh failures

# See which models are available
./run.sh models

# See which prompt templates are loaded
./run.sh prompts

# Run the test suite
./run.sh test
```

---

## API Endpoints

All endpoints are also documented in the auto-generated Swagger UI at `/docs`.

### `POST /generate`

Send a prompt and get an LLM response. The interaction is automatically logged.

**Request body** (JSON):

```json
{
  "prompt": "What is FastAPI?",
  "model_id": "gemini-2.0-flash",
  "response_format": "plain_text",
  "tags": ["demo"]
}
```

**Success response** (200):

```json
{
  "content": "FastAPI is a modern, high-performance web framework...",
  "model_used": "gemini-2.0-flash",
  "latency_ms": 842,
  "prompt_tokens": 5,
  "completion_tokens": 47,
  "quality_tag": "good",
  "trace_id": "a1b2c3d4-...",
  "response_format": "plain_text",
  "format_valid": true,
  "repair_attempted": false,
  "fallback_model_used": false
}
```

**Error response** (502):

```json
{
  "error_code": "generation_failed",
  "message": "429 RESOURCE_EXHAUSTED...",
  "retryable": true,
  "trace_id": "e5f6g7h8-..."
}
```

### `GET /logs?limit=100&offset=0`

Returns recent interaction records (newest first). Each record includes trace_id, timestamps, model, prompt, outputs, latency, errors, quality tag.

| Query param | Default | Description |
|---|---|---|
| `limit` | `100` | Number of records to return (max 500) |
| `offset` | `0` | Skip the first N records (for pagination) |

```bash
# Via run.sh
./run.sh logs

# Via curl (last 10 interactions)
curl -s http://127.0.0.1:8000/logs?limit=10 | python3 -m json.tool

# Page 2 (records 11-20)
curl -s "http://127.0.0.1:8000/logs?limit=10&offset=10" | python3 -m json.tool
```

### `GET /failures?limit=100&offset=0`

Same structure as `/logs`, filtered to `status = failure` only. Same `limit` and `offset` params.

```bash
./run.sh failures

# Via curl
curl -s http://127.0.0.1:8000/failures | python3 -m json.tool
```

### `GET /metrics`

Aggregate analytics across all interactions:

```bash
./run.sh metrics

# Via curl
curl -s http://127.0.0.1:8000/metrics | python3 -m json.tool
```

Example response:

```json
{
  "total_requests": 150,
  "failures": 3,
  "avg_latency_ms": 623.4,
  "quality_distribution": {"good": 140, "uncertain": 7, "bad": 3},
  "requests_by_model": {"gemini-2.5-flash-lite": 120, "gemini-2.5-flash": 30},
  "format_validation_failures": 1,
  "repair_attempts_logged": 1
}
```

### `GET /models`

Lists allowed models, defaults, and feature flag status.

```bash
./run.sh models

# Via curl
curl -s http://127.0.0.1:8000/models | python3 -m json.tool
```

### `GET /prompts`

Lists all loaded prompt templates with their IDs, versions, and required variable keys.

```bash
./run.sh prompts

# Via curl
curl -s http://127.0.0.1:8000/prompts | python3 -m json.tool
```

### `GET /health`

Returns `{"status": "ok"}`. Useful as a liveness probe.

```bash
curl -s http://127.0.0.1:8000/health
```

### Direct `curl` to `POST /generate`

If you prefer `curl` over `run.sh`:

```bash
# Simple prompt
curl -s -X POST http://127.0.0.1:8000/generate \
  -H "Content-Type: application/json" \
  -d '{"prompt":"What is FastAPI?"}' | python3 -m json.tool

# With model override and tags
curl -s -X POST http://127.0.0.1:8000/generate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "Explain REST APIs in 3 sentences.",
    "model_id": "gemini-2.5-flash",
    "response_format": "markdown",
    "tags": ["demo"]
  }' | python3 -m json.tool

# Using a template
curl -s -X POST http://127.0.0.1:8000/generate \
  -H "Content-Type: application/json" \
  -d '{
    "template_id": "summarize",
    "template_variables": {"text": "Your long text here..."},
    "response_format": "plain_text"
  }' | python3 -m json.tool

# Request JSON output with schema validation
curl -s -X POST http://127.0.0.1:8000/generate \
  -H "Content-Type: application/json" \
  -d '{
    "prompt": "List 3 programming languages with their year of creation",
    "response_format": "json_object",
    "json_schema": {
      "type": "array",
      "items": {
        "type": "object",
        "properties": {"name": {"type":"string"}, "year": {"type":"integer"}},
        "required": ["name","year"]
      }
    }
  }' | python3 -m json.tool
```

---

## Prompt Templates

Templates live as JSON files in the `prompts/` directory (configurable via `PROMPTS_DIR`).

### Template format

```json
{
  "id": "summarize",
  "version": "1",
  "description": "Summarize supplied text in two short sentences.",
  "system": "You write concise, accurate summaries. No preamble.",
  "user_template": "Summarize the following in two sentences:\n\n{{text}}",
  "variables_required": ["text"]
}
```

| Field | Required | Description |
|---|---|---|
| `id` | Yes | Template identifier (used in `template_id` request field) |
| `version` | Yes | Version string (latest is auto-selected when version is omitted) |
| `description` | No | Human-readable description |
| `system` | No | System instruction sent to the model |
| `user_template` | Yes | The prompt body. Use `{{variable}}` for placeholders. |
| `variables_required` | No | List of variable names that must be provided |

### Adding a new template

1. Create a JSON file in `prompts/` (e.g. `prompts/translate_v1.json`).
2. Restart the server (or it picks it up on next startup).
3. Verify with `./run.sh prompts` or `GET /prompts`.
4. Use it: `./run.sh generate -t translate --template-vars '{"text":"Hello","target":"Spanish"}'`

---

## Output Formats

Set `response_format` in the request (or `--format` in `run.sh`):

| Format | Behavior |
|---|---|
| `plain_text` | Returns raw model text, stripped. Fails if empty. |
| `markdown` | Same as plain_text (model output is typically already markdown). |
| `json_object` | Tells Gemini to respond in JSON. Output is parsed and optionally validated against `json_schema`. If invalid and `ENABLE_JSON_REPAIR=True`, a single repair call is attempted using the escalation model. Both `content` (raw JSON string) and `parsed_json` (dict) are returned. |

---

## Working with External Text Files

Most real-world use cases involve passing the **content of a file** to the LLM -- not typing the prompt inline. There are two ways to do this:

### Method 1: `-f` / `--file` (single file as the entire prompt)

The file's content **becomes** the prompt. Use this when your file already contains the full question or instruction.

```bash
# The entire contents of report.txt is sent as the prompt
./run.sh generate -f report.txt

# You can combine it with a model override
./run.sh generate -f report.txt -m gemini-2.5-flash
```

### Method 2: `-t` / `--template` with `--template-vars` (file content injected into a template)

This is the **recommended approach** when you want a reusable instruction (summarize, analyse, extract) applied to different texts. The file content is passed as a template variable.

```bash
# Summarize a file
./run.sh generate -t summarize \
  --template-vars "{\"text\":\"$(cat report.txt)\"}"

# Analyse a file
./run.sh generate -t analyse \
  --template-vars "{\"text\":\"$(cat feedback.txt)\"}"

# Extract structured data as JSON
./run.sh generate -t extract --format json_object \
  --template-vars "{\"text\":\"$(cat article.txt)\"}"
```

The `$(cat file.txt)` shell substitution reads the file and injects it into the JSON. The template wraps it with the right instruction and system prompt.

### Available templates

| Template ID | What it does | Variable |
|---|---|---|
| `summarize` | Two-sentence summary | `{{text}}` |
| `analyse` | Key themes, sentiment, actionable insights | `{{text}}` |
| `extract` | Structured JSON extraction (people, dates, topics) | `{{text}}` |

Add your own by dropping a JSON file in `prompts/` (see [Prompt Templates](#prompt-templates)).

---

## Batch Processing a Folder of Files

The `batch` action runs a prompt or template across **every `.txt` file** in a directory. Each file is processed independently and results are saved to an output folder.

### Syntax

```bash
./run.sh batch -d <INPUT_FOLDER> [OPTIONS]
```

### How it works

1. Reads every `.txt` file in the input folder.
2. For each file:
   - If `-t template` is set: the file content is injected as the `{{text}}` variable.
   - If `-p "prefix"` is set: the prefix + file content are concatenated as the prompt.
   - If neither is set: the raw file content is sent as the prompt.
3. Calls `POST /generate` for each file.
4. Saves two output files per input:
   - `<name>.json` -- the full API response (model used, latency, quality tag, tokens, etc.)
   - `<name>_output.txt` -- just the content/answer as plain text.
5. Prints a summary: how many succeeded vs failed.

### Options

| Flag | Description | Default |
|---|---|---|
| `-d, --dir FOLDER` | Input folder containing `.txt` files | (required) |
| `-o, --output FOLDER` | Output folder for results | `batch_output/` |
| `-t, --template ID` | Template to apply to each file | -- |
| `-p, --prompt "TEXT"` | Prompt prefix prepended to each file | -- |
| `-m, --model MODEL` | Model override | Server default |
| `--format FORMAT` | Output format | `plain_text` |
| `--tags TAG1,TAG2` | Extra tags (auto-adds `batch` + filename) | -- |

### Examples

```bash
# Summarize every file in a folder
./run.sh batch -t summarize -d ./my_texts/ -o ./summaries/

# Analyse every file with a specific model
./run.sh batch -t analyse -d ./feedback/ -o ./analysis/ -m gemini-2.5-flash

# Extract JSON from every file
./run.sh batch -t extract -d ./articles/ -o ./extracted/ --format json_object

# Raw prompt: ask a question about each file's content
./run.sh batch -d ./docs/ -p "List the three most important points from this text:"

# After batch, check aggregate metrics
./run.sh metrics
```

### Output folder structure

```
summaries/
|-- report1.json            # Full API response (model, latency, quality, tokens...)
|-- report1_output.txt      # Just the summary text
|-- report2.json
|-- report2_output.txt
|-- meeting_notes.json
|-- meeting_notes_output.txt
```

---

## Use Cases and Recipes

### Summarize a single document

```bash
./run.sh generate -t summarize --template-vars "{\"text\":\"$(cat quarterly_report.txt)\"}"
```

### Analyse customer feedback in bulk

```bash
mkdir -p feedback_results
./run.sh batch -t analyse -d ./customer_feedback/ -o ./feedback_results/
```

### Extract structured data from articles into JSON

```bash
./run.sh batch -t extract -d ./news_articles/ -o ./extracted/ --format json_object
```

### Compare models on the same input

```bash
./run.sh generate -f paper.txt -m gemini-2.5-flash-lite --tags "model-comparison"
./run.sh generate -f paper.txt -m gemini-2.5-flash --tags "model-comparison"
./run.sh metrics   # compare latency and quality per model
```

### Process a folder then inspect failures

```bash
./run.sh batch -t summarize -d ./reports/ -o ./out/
./run.sh failures   # see which files failed and why
```

### Feed a long text file as a raw prompt

```bash
echo "Explain the implications of this legal document:" > /tmp/q.txt
cat contract.pdf.txt >> /tmp/q.txt
./run.sh generate -f /tmp/q.txt
```

---

## Where Do I Find My Output?

When you test a prompt, the output is available in **three places**:

### 1. Terminal (immediate)

The `./run.sh generate` command prints the full JSON response directly in your terminal, including the `content` field with the model's answer, `latency_ms`, `quality_tag`, `trace_id`, and more.

```bash
./run.sh generate -p "What is FastAPI?"
# ── Request ──
# { "prompt": "What is FastAPI?", ... }
#
# ── Response (200) ──
# { "content": "FastAPI is a modern...", "model_used": "gemini-2.5-flash-lite", ... }
```

### 2. SQLite database (permanent record)

Every call -- success or failure -- is persisted to `data/observability.db`. You can query it directly:

```bash
# Last 5 interactions (trace_id, model, quality, latency, first 80 chars of output)
sqlite3 data/observability.db \
  "SELECT trace_id, model_id, quality_tag, latency_ms, substr(raw_output,1,80) \
   FROM interactions ORDER BY id DESC LIMIT 5;"
```

### 3. REST API (query anytime while server is running)

| What you want | CLI command | Browser URL |
|---|---|---|
| All past interactions | `./run.sh logs` | http://127.0.0.1:8000/logs |
| Only failures | `./run.sh failures` | http://127.0.0.1:8000/failures |
| Aggregate stats | `./run.sh metrics` | http://127.0.0.1:8000/metrics |
| Interactive docs | -- | http://127.0.0.1:8000/docs |

Each log record includes the full rendered prompt, raw model output, formatted output, latency, token counts, quality tag, and error details if any.

---

## Outputs and Data Files

### SQLite Database

**Location**: `./data/observability.db` (configurable via `DATABASE_PATH`).

Created automatically on first server startup. Contains one table:

**`interactions`** -- one row per `/generate` call (success or failure):

| Column | Description |
|---|---|
| `id` | Auto-increment primary key |
| `trace_id` | UUID linking the log to the API response |
| `created_at` | Timestamp (UTC) |
| `status` | `success` or `failure` |
| `model_id` | Gemini model that was called |
| `rendered_prompt` | Final prompt text sent to the model |
| `system_instruction` | System prompt (if template provided one) |
| `raw_output` | Verbatim model response |
| `formatted_output` | Post-processed output |
| `response_format` | `plain_text`, `markdown`, or `json_object` |
| `json_validation_ok` | `1`/`0`/`NULL` -- JSON format validation result |
| `latency_ms` | Wall-clock time |
| `prompt_tokens` | Input tokens (if reported by Gemini) |
| `completion_tokens` | Output tokens |
| `error_message` | Error text (if failed) |
| `error_code` | `generation_failed` or `invalid_output` |
| `provider_error_class` | `rate_limit`, `timeout`, `provider_error`, etc. |
| `quality_tag` | `good`, `bad`, `uncertain` |
| `template_id` | Template used (if any) |
| `template_version` | Template version |
| `attempt_count` | How many retry attempts were made |
| `repair_attempted` | `1` if a JSON repair call was made |
| `fallback_used` | `1` if a fallback/escalation model was used |
| `client` | Client identifier |
| `session` | Session identifier |
| `tags` | Comma-separated tags |
| `request_id` | Client-supplied correlation ID |
| `metadata_json` | Extra metadata (cache hits, format errors) |

### Server Logs

Written to **stdout** in the format `TIMESTAMP LEVEL LOGGER MESSAGE`. Includes Gemini API warnings, retry events, and persistence errors. Controlled by `LOG_LEVEL`.

---

## Running Tests

```bash
# Via run.sh
./run.sh test

# Or directly
source venv/bin/activate
pytest tests/ -v
```

Tests use a temporary SQLite database and mock the Gemini adapter (no real API calls are made). The suite covers:
- Health and metadata endpoints.
- Full `/generate` flow with log persistence verification.
- Output format validation (JSON Schema, fence stripping, empty checks).
- Prompt template rendering and variable substitution.
- Quality classification heuristics.

---

## Model Strategy

The system defaults to the **cheapest Gemini model** for high throughput:

| Role | Default Model | When it is used |
|---|---|---|
| Primary (cheap) | `gemini-2.5-flash-lite` | Every `/generate` call |
| Fallback | `gemini-2.5-flash` | Auto-escalation on failure (if enabled) |
| Escalation | `gemini-2.5-flash` | JSON repair calls |

Override per-request with `model_id` in the request body or `-m` in `run.sh`. Override defaults globally with environment variables (`GEMINI_DEFAULT_MODEL`, etc.). Restrict allowed models with `GEMINI_MODEL_ALLOWLIST`.

Rate limits are per Google Cloud project (RPM, TPM, RPD). The adapter classifies 429 errors as `rate_limit`, logs them, and retries with exponential backoff.

---

## Feature Toggles

All toggles are set via environment variables (or `.env` file). Restart the server after changing.

### Change the default model

```bash
# In .env
GEMINI_DEFAULT_MODEL=gemini-2.5-flash
```

### Restrict which models can be used

```bash
# Only allow these two models (comma-separated)
GEMINI_MODEL_ALLOWLIST=gemini-2.5-flash-lite,gemini-2.5-flash
```

### Enable response caching

Caches identical prompts in memory for a configurable TTL. Useful during development to avoid repeated API calls.

```bash
ENABLE_RESPONSE_CACHE=True
RESPONSE_CACHE_TTL_SECONDS=120
```

### Enable auto-escalation

When a primary model call fails, automatically retry with the fallback model, then the escalation model.

```bash
ENABLE_AUTO_ESCALATION=True
```

### Disable JSON auto-repair

By default, if a `json_object` response fails schema validation, a repair call is attempted using the escalation model. To disable:

```bash
ENABLE_JSON_REPAIR=False
```

### Adjust retry and timeout behaviour

```bash
GEMINI_MAX_RETRIES=5
GEMINI_RETRY_BASE_DELAY=1.0
GEMINI_REQUEST_TIMEOUT=60.0
```

### Change the log level

```bash
LOG_LEVEL=DEBUG
```

---

## SQLite Query Cheat Sheet

The database file is at `data/observability.db`. You can query it anytime, even while the server is running.

```bash
# Last 10 interactions: trace_id, model, status, quality, latency
sqlite3 data/observability.db \
  "SELECT trace_id, model_id, status, quality_tag, latency_ms
   FROM interactions ORDER BY id DESC LIMIT 10;"

# All failures with error messages
sqlite3 data/observability.db \
  "SELECT trace_id, model_id, error_message, created_at
   FROM interactions WHERE status='failure' ORDER BY id DESC;"

# Average latency per model
sqlite3 data/observability.db \
  "SELECT model_id, COUNT(*) as calls, ROUND(AVG(latency_ms),1) as avg_ms
   FROM interactions GROUP BY model_id;"

# Quality distribution
sqlite3 data/observability.db \
  "SELECT quality_tag, COUNT(*) as count
   FROM interactions GROUP BY quality_tag;"

# Find interactions by tag
sqlite3 data/observability.db \
  "SELECT trace_id, model_id, substr(raw_output,1,80)
   FROM interactions WHERE tags LIKE '%batch%' ORDER BY id DESC LIMIT 5;"

# Total token usage
sqlite3 data/observability.db \
  "SELECT SUM(prompt_tokens) as total_input, SUM(completion_tokens) as total_output
   FROM interactions;"

# Full details for a specific trace
sqlite3 -header data/observability.db \
  "SELECT * FROM interactions WHERE trace_id='YOUR-TRACE-ID-HERE';"

# Export all logs to CSV
sqlite3 -header -csv data/observability.db \
  "SELECT * FROM interactions;" > interactions_export.csv
```

---

## Quick Reference Cheat Sheet

Copy-paste-ready commands for every common operation.

### Setup

```bash
cd fast-api-project-with-llm
python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt
cp .env.example .env     # then edit .env and add your GEMINI_API_KEY
```

### Server

```bash
./run.sh server                                    # start with hot-reload
./run.sh server --host 0.0.0.0 --port 9000         # custom host/port
```

### Generate (single prompt)

```bash
./run.sh generate                                  # default prompt + default model
./run.sh generate -p "Your question here"          # inline prompt
./run.sh generate -f my_file.txt                   # prompt from file
./run.sh generate -f my_file.txt -m gemini-2.5-flash  # file + model override
./run.sh generate -t summarize --template-vars "{\"text\":\"$(cat doc.txt)\"}"  # template + file
./run.sh generate -t analyse --template-vars "{\"text\":\"$(cat doc.txt)\"}"    # analyse template
./run.sh generate -t extract --format json_object --template-vars "{\"text\":\"$(cat doc.txt)\"}"  # JSON extraction
./run.sh generate -p "List 3 facts" --format json_object                       # JSON output
./run.sh generate -p "Explain X" --format markdown                             # markdown output
./run.sh generate -p "Test prompt" --tags "experiment,v2"                      # with tags
```

### Batch (entire folder)

```bash
./run.sh batch -t summarize -d ./texts/ -o ./out/          # summarize every file
./run.sh batch -t analyse -d ./texts/ -o ./out/            # analyse every file
./run.sh batch -t extract -d ./texts/ -o ./out/ --format json_object  # extract JSON from each
./run.sh batch -d ./texts/ -p "Translate to French:"       # raw prompt + file content
./run.sh batch -d ./texts/ -o ./out/ -m gemini-2.5-flash   # model override for batch
```

### Observe and debug

```bash
./run.sh logs                                      # all recent interactions
./run.sh failures                                  # only failed calls
./run.sh metrics                                   # aggregate stats
./run.sh models                                    # allowed models + feature flags
./run.sh prompts                                   # loaded templates
```

### Test

```bash
./run.sh test                                      # run pytest suite
```

### SQLite (direct queries)

```bash
sqlite3 data/observability.db "SELECT COUNT(*) FROM interactions;"          # total rows
sqlite3 data/observability.db "SELECT * FROM interactions ORDER BY id DESC LIMIT 1;"  # last call
sqlite3 -header -csv data/observability.db "SELECT * FROM interactions;" > export.csv  # export CSV
```

### Help

```bash
./run.sh --help                                    # full help with all flags and examples
```

### Swagger UI

Open **http://127.0.0.1:8000/docs** in your browser for interactive API documentation with a built-in "Try it out" feature for every endpoint.
