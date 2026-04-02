# LLMLens — Runbook

## Setup

```bash
cd fast-api-project-with-llm
python3 -m venv .venv
source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
```

Set a Gemini API key (Google AI Studio). The app reads `GEMINI_API_KEY` or, for legacy local files, `google-api-key` from `.env`.

```bash
cp .env.example .env
# edit .env
```

Optional environment variables: see [`app/core/config.py`](app/core/config.py) (`GEMINI_DEFAULT_MODEL`, `GEMINI_MODEL_ALLOWLIST`, `ENABLE_AUTO_ESCALATION`, `ENABLE_JSON_REPAIR`, `ENABLE_RESPONSE_CACHE`, `DATABASE_PATH`, `PROMPTS_DIR`).

## Run

```bash
cd fast-api-project-with-llm
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Open `http://127.0.0.1:8000/docs`.

## Prompt templates

Add JSON files under `prompts/` (or `PROMPTS_DIR`). Each file must include: `id`, `version`, `user_template`, and optionally `system`, `description`, `variables_required`. Placeholders use `{{variable}}` syntax. List templates with `GET /prompts`.

## Tests

```bash
cd fast-api-project-with-llm
source .venv/bin/activate
pytest -q
```
