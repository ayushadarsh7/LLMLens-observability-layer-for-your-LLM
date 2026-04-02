#!/usr/bin/env bash
set -euo pipefail

# ─── project root (wherever this script lives) ──────────────────────────────
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

VENV="venv"
HOST="127.0.0.1"
PORT="8000"
BASE_URL="http://${HOST}:${PORT}"

# ─── defaults ────────────────────────────────────────────────────────────────
MODEL=""                           # empty ⇒ server default (gemini-2.0-flash-lite)
PROMPT="Explain how a CPU works in three sentences."
PROMPT_FILE=""
TEMPLATE_ID=""
TEMPLATE_VERSION=""
TEMPLATE_VARS="{}"
FORMAT="plain_text"                # plain_text | markdown | json_object
JSON_SCHEMA=""
TAGS=""
BATCH_DIR=""
OUTPUT_DIR=""
ACTION="generate"                  # generate | batch | server | logs | failures | metrics | models | prompts | test

# ─── colours ─────────────────────────────────────────────────────────────────
C_BOLD="\033[1m"
C_GREEN="\033[32m"
C_CYAN="\033[36m"
C_YELLOW="\033[33m"
C_RED="\033[31m"
C_RESET="\033[0m"

# ─── help ────────────────────────────────────────────────────────────────────
usage() {
  echo -e "${C_BOLD}LLMLens -- Pipeline Runner${C_RESET}"
  echo ""
  echo -e "${C_CYAN}Usage:${C_RESET}"
  echo "  ./run.sh [ACTION] [OPTIONS]"
  echo ""
  echo -e "${C_CYAN}Actions (first positional arg, default: generate):${C_RESET}"
  echo "  generate    Send a prompt to /generate and display the result"
  echo "  batch       Run a prompt/template over every .txt file in a folder"
  echo "  server      Start the FastAPI server (uvicorn --reload)"
  echo "  logs        Fetch recent interaction logs       (GET /logs)"
  echo "  failures    Fetch failed interactions            (GET /failures)"
  echo "  metrics     Fetch aggregate metrics              (GET /metrics)"
  echo "  models      List allowed models & defaults       (GET /models)"
  echo "  prompts     List available prompt templates      (GET /prompts)"
  echo "  test        Run the pytest suite"
  echo ""
  echo -e "${C_CYAN}Options:${C_RESET}"
  echo "  -m, --model MODEL_ID         Gemini model id (default: server config)"
  echo "  -p, --prompt \"TEXT\"           Inline prompt text"
  echo "  -f, --file   PATH            Read prompt from a text file instead"
  echo "  -t, --template ID            Use a prompt template by id"
  echo "      --template-version VER   Template version (latest if omitted)"
  echo "      --template-vars JSON     JSON object of template variables"
  echo "      --format FORMAT          Response format: plain_text, markdown, json_object"
  echo "                               (default: plain_text)"
  echo "      --json-schema JSON       JSON Schema string (used with --format json_object)"
  echo "      --tags TAG1,TAG2         Comma-separated tags for the interaction"
  echo "  -d, --dir   FOLDER           Input folder of .txt files (batch mode)"
  echo "  -o, --output FOLDER          Output folder for batch results (default: batch_output/)"
  echo "      --host HOST              Server host  (default: 127.0.0.1)"
  echo "      --port PORT              Server port  (default: 8000)"
  echo "  -h, --help                   Show this help message"
  echo ""
  echo -e "${C_CYAN}Examples:${C_RESET}"
  echo "  # Start the server"
  echo "  ./run.sh server"
  echo ""
  echo "  # Generate with default model + inline prompt"
  echo "  ./run.sh generate -p \"What is FastAPI?\""
  echo ""
  echo "  # Generate with a specific model + prompt from file"
  echo "  ./run.sh generate -m gemini-2.5-flash -f my_prompt.txt"
  echo ""
  echo "  # Generate using a template"
  echo "  ./run.sh generate -t summarize --template-vars '{\"text\":\"FastAPI is a modern web framework.\"}'"
  echo ""
  echo "  # Get structured JSON output"
  echo "  ./run.sh generate -p \"List 3 colours\" --format json_object"
  echo ""
  echo "  # View metrics"
  echo "  ./run.sh metrics"
  echo ""
  echo "  # Run tests"
  echo "  ./run.sh test"
  echo ""
  echo "  # Batch: summarize every .txt file in a folder"
  echo "  ./run.sh batch -t summarize -d ./my_texts/ -o ./results/"
  echo ""
  echo "  # Batch: raw prompt over a folder (file content becomes the prompt)"
  echo "  ./run.sh batch -d ./my_texts/ -p \"Analyse the following text:\""
  exit 0
}

# ─── parse action ────────────────────────────────────────────────────────────
if [[ $# -gt 0 && ! "$1" =~ ^- ]]; then
  ACTION="$1"
  shift
fi

# ─── parse flags ─────────────────────────────────────────────────────────────
while [[ $# -gt 0 ]]; do
  case "$1" in
    -h|--help)           usage ;;
    -m|--model)          MODEL="$2";            shift 2 ;;
    -p|--prompt)         PROMPT="$2";           shift 2 ;;
    -f|--file)           PROMPT_FILE="$2";      shift 2 ;;
    -t|--template)       TEMPLATE_ID="$2";      shift 2 ;;
    --template-version)  TEMPLATE_VERSION="$2"; shift 2 ;;
    --template-vars)     TEMPLATE_VARS="$2";    shift 2 ;;
    --format)            FORMAT="$2";           shift 2 ;;
    --json-schema)       JSON_SCHEMA="$2";      shift 2 ;;
    --tags)              TAGS="$2";             shift 2 ;;
    -d|--dir)            BATCH_DIR="$2";        shift 2 ;;
    -o|--output)         OUTPUT_DIR="$2";       shift 2 ;;
    --host)              HOST="$2"; BASE_URL="http://${HOST}:${PORT}"; shift 2 ;;
    --port)              PORT="$2"; BASE_URL="http://${HOST}:${PORT}"; shift 2 ;;
    *)
      echo -e "${C_RED}Unknown option: $1${C_RESET}" >&2
      echo "Run  ./run.sh --help  for usage." >&2
      exit 1
      ;;
  esac
done

# ─── helpers ─────────────────────────────────────────────────────────────────
ensure_venv() {
  if [[ ! -d "$VENV" ]]; then
    echo -e "${C_YELLOW}Creating virtual environment in ${VENV}/ ...${C_RESET}"
    python3 -m venv "$VENV"
    "$PIP" install -q -r requirements.txt
  fi
}

PY="$VENV/bin/python"
PIP="$VENV/bin/pip"

wait_for_server() {
  local retries=30
  while ! curl -sf "${BASE_URL}/health" >/dev/null 2>&1; do
    retries=$((retries - 1))
    if [[ $retries -le 0 ]]; then
      echo -e "${C_RED}Server did not become healthy at ${BASE_URL}/health${C_RESET}" >&2
      exit 1
    fi
    sleep 0.5
  done
}

pretty_json() {
  python3 -m json.tool 2>/dev/null || cat
}

# ─── action: server ─────────────────────────────────────────────────────────
do_server() {
  ensure_venv
  echo -e "${C_GREEN}Starting server at ${BASE_URL} ...${C_RESET}"
  echo -e "${C_CYAN}Swagger docs → ${BASE_URL}/docs${C_RESET}"
  exec "$PY" -m uvicorn app.main:app --reload --host "$HOST" --port "$PORT"
}

# ─── action: test ────────────────────────────────────────────────────────────
do_test() {
  ensure_venv
  echo -e "${C_GREEN}Running pytest ...${C_RESET}"
  exec "$PY" -m pytest tests/ -v
}

# ─── action: generate ───────────────────────────────────────────────────────
do_generate() {
  if [[ -n "$PROMPT_FILE" ]]; then
    if [[ ! -f "$PROMPT_FILE" ]]; then
      echo -e "${C_RED}File not found: ${PROMPT_FILE}${C_RESET}" >&2
      exit 1
    fi
    PROMPT="$(cat "$PROMPT_FILE")"
  fi

  local payload
  payload=$(
    MODEL="$MODEL" \
    PROMPT="$PROMPT" \
    TEMPLATE_ID="$TEMPLATE_ID" \
    TEMPLATE_VERSION="$TEMPLATE_VERSION" \
    TEMPLATE_VARS="$TEMPLATE_VARS" \
    FORMAT="$FORMAT" \
    JSON_SCHEMA="$JSON_SCHEMA" \
    TAGS="$TAGS" \
    python3 -c '
import json, os

body = {}
tid = os.environ.get("TEMPLATE_ID", "")
if tid:
    body["template_id"] = tid
    tv = os.environ.get("TEMPLATE_VERSION", "")
    if tv:
        body["template_version"] = tv
    body["template_variables"] = json.loads(os.environ.get("TEMPLATE_VARS", "{}"))
else:
    body["prompt"] = os.environ["PROMPT"]

model = os.environ.get("MODEL", "")
if model:
    body["model_id"] = model

body["response_format"] = os.environ.get("FORMAT", "plain_text")

js = os.environ.get("JSON_SCHEMA", "")
if js:
    body["json_schema"] = json.loads(js)

tags = os.environ.get("TAGS", "")
if tags:
    body["tags"] = [t.strip() for t in tags.split(",") if t.strip()]

print(json.dumps(body, indent=2))
')

  echo -e "${C_CYAN}── Request ──${C_RESET}"
  echo "$payload"

  local http_code body_file
  body_file=$(mktemp)
  http_code=$(curl -s -o "$body_file" -w "%{http_code}" \
    -X POST "${BASE_URL}/generate" \
    -H "Content-Type: application/json" \
    -d "$payload")

  echo ""
  if [[ "$http_code" -ge 200 && "$http_code" -lt 300 ]]; then
    echo -e "${C_GREEN}── Response (${http_code}) ──${C_RESET}"
  else
    echo -e "${C_RED}── Response (${http_code}) ──${C_RESET}"
  fi
  cat "$body_file" | pretty_json
  rm -f "$body_file"
}

# ─── action: batch ───────────────────────────────────────────────────────────
do_batch() {
  if [[ -z "$BATCH_DIR" ]]; then
    echo -e "${C_RED}batch requires -d/--dir FOLDER${C_RESET}" >&2
    exit 1
  fi
  if [[ ! -d "$BATCH_DIR" ]]; then
    echo -e "${C_RED}Directory not found: ${BATCH_DIR}${C_RESET}" >&2
    exit 1
  fi

  local out_dir="${OUTPUT_DIR:-batch_output}"
  mkdir -p "$out_dir"

  local files=("$BATCH_DIR"/*.txt)
  if [[ ${#files[@]} -eq 0 || ! -f "${files[0]}" ]]; then
    echo -e "${C_RED}No .txt files found in ${BATCH_DIR}${C_RESET}" >&2
    exit 1
  fi

  local total=${#files[@]}
  local count=0
  local ok=0
  local fail=0

  echo -e "${C_BOLD}Batch processing ${total} file(s) from ${BATCH_DIR}${C_RESET}"
  echo -e "${C_CYAN}Results will be saved to ${out_dir}/${C_RESET}"
  echo ""

  for filepath in "${files[@]}"; do
    count=$((count + 1))
    local basename
    basename="$(basename "$filepath" .txt)"
    local file_content
    file_content="$(cat "$filepath")"

    echo -e "${C_CYAN}[${count}/${total}] ${basename}${C_RESET}"

    local payload
    payload=$(
      MODEL="$MODEL" \
      FILE_CONTENT="$file_content" \
      PROMPT="$PROMPT" \
      TEMPLATE_ID="$TEMPLATE_ID" \
      TEMPLATE_VERSION="$TEMPLATE_VERSION" \
      FORMAT="$FORMAT" \
      JSON_SCHEMA="$JSON_SCHEMA" \
      TAGS="$TAGS" \
      BASENAME="$basename" \
      python3 -c '
import json, os

body = {}
file_content = os.environ["FILE_CONTENT"]
tid = os.environ.get("TEMPLATE_ID", "")
prompt_prefix = os.environ.get("PROMPT", "")

if tid:
    body["template_id"] = tid
    tv = os.environ.get("TEMPLATE_VERSION", "")
    if tv:
        body["template_version"] = tv
    body["template_variables"] = {"text": file_content}
elif prompt_prefix:
    body["prompt"] = prompt_prefix + "\n\n" + file_content
else:
    body["prompt"] = file_content

model = os.environ.get("MODEL", "")
if model:
    body["model_id"] = model

body["response_format"] = os.environ.get("FORMAT", "plain_text")

js = os.environ.get("JSON_SCHEMA", "")
if js:
    body["json_schema"] = json.loads(js)

tags_str = os.environ.get("TAGS", "")
tags = [t.strip() for t in tags_str.split(",") if t.strip()] if tags_str else []
tags.append("batch")
tags.append(os.environ.get("BASENAME", ""))
body["tags"] = tags

print(json.dumps(body))
')

    local http_code body_file
    body_file=$(mktemp)
    http_code=$(curl -s -o "$body_file" -w "%{http_code}" \
      -X POST "${BASE_URL}/generate" \
      -H "Content-Type: application/json" \
      -d "$payload")

    if [[ "$http_code" -ge 200 && "$http_code" -lt 300 ]]; then
      ok=$((ok + 1))
      echo -e "  ${C_GREEN}OK (${http_code})${C_RESET}"
    else
      fail=$((fail + 1))
      echo -e "  ${C_RED}FAIL (${http_code})${C_RESET}"
    fi

    # Save full response JSON
    cat "$body_file" | python3 -m json.tool > "${out_dir}/${basename}.json" 2>/dev/null \
      || cp "$body_file" "${out_dir}/${basename}.json"

    # Extract just the content field into a readable .txt
    python3 -c "
import json, sys
try:
    d = json.load(open('${body_file}'))
    c = d.get('content') or d.get('message') or json.dumps(d, indent=2)
    print(c)
except:
    print(open('${body_file}').read())
" > "${out_dir}/${basename}_output.txt"

    rm -f "$body_file"
  done

  echo ""
  echo -e "${C_BOLD}Batch complete: ${ok} succeeded, ${fail} failed out of ${total}${C_RESET}"
  echo -e "Full responses  : ${out_dir}/<name>.json"
  echo -e "Content-only    : ${out_dir}/<name>_output.txt"
}

# ─── action: simple GET endpoints ───────────────────────────────────────────
do_get() {
  local endpoint="$1"
  echo -e "${C_CYAN}GET ${BASE_URL}/${endpoint}${C_RESET}"
  curl -s "${BASE_URL}/${endpoint}" | pretty_json
}

# ─── dispatch ────────────────────────────────────────────────────────────────
case "$ACTION" in
  server)    do_server ;;
  test)      do_test ;;
  generate)  do_generate ;;
  batch)     do_batch ;;
  logs)      do_get "logs" ;;
  failures)  do_get "failures" ;;
  metrics)   do_get "metrics" ;;
  models)    do_get "models" ;;
  prompts)   do_get "prompts" ;;
  -h|--help|help) usage ;;
  *)
    echo -e "${C_RED}Unknown action: ${ACTION}${C_RESET}" >&2
    echo "Run  ./run.sh --help  for usage." >&2
    exit 1
    ;;
esac
