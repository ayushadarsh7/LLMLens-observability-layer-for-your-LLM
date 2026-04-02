from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from app.schemas.interaction_log import InteractionLogRead, InteractionLogRecord


class LogRepository:
    def __init__(self, db_path: str) -> None:
        self._path = db_path

    def connect(self) -> sqlite3.Connection:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self._path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def init_schema(self, conn: sqlite3.Connection | None = None) -> None:
        own = conn is None
        if own:
            conn = self.connect()
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trace_id TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    status TEXT NOT NULL,
                    model_id TEXT NOT NULL,
                    rendered_prompt TEXT NOT NULL,
                    system_instruction TEXT,
                    raw_output TEXT,
                    formatted_output TEXT,
                    response_format TEXT NOT NULL,
                    json_validation_ok INTEGER,
                    latency_ms INTEGER,
                    prompt_tokens INTEGER,
                    completion_tokens INTEGER,
                    error_message TEXT,
                    error_code TEXT,
                    provider_error_class TEXT,
                    quality_tag TEXT,
                    template_id TEXT,
                    template_version TEXT,
                    attempt_count INTEGER DEFAULT 1,
                    repair_attempted INTEGER DEFAULT 0,
                    fallback_used INTEGER DEFAULT 0,
                    client TEXT,
                    session TEXT,
                    tags TEXT,
                    request_id TEXT,
                    metadata_json TEXT
                )
                """
            )
            conn.execute("CREATE INDEX IF NOT EXISTS idx_interactions_trace ON interactions(trace_id)")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_interactions_created ON interactions(created_at)")
            conn.commit()
        finally:
            if own:
                conn.close()

    def insert(self, conn: sqlite3.Connection, record: InteractionLogRecord) -> int:
        meta = record.metadata_json
        cur = conn.execute(
            """
            INSERT INTO interactions (
              trace_id, status, model_id, rendered_prompt, system_instruction,
              raw_output, formatted_output, response_format, json_validation_ok,
              latency_ms, prompt_tokens, completion_tokens, error_message, error_code,
              provider_error_class, quality_tag, template_id, template_version,
              attempt_count, repair_attempted, fallback_used,
              client, session, tags, request_id, metadata_json
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            (
                record.trace_id,
                record.status.value,
                record.model_id,
                record.rendered_prompt,
                record.system_instruction,
                record.raw_output,
                record.formatted_output,
                record.response_format.value,
                None if record.json_validation_ok is None else int(record.json_validation_ok),
                record.latency_ms,
                record.prompt_tokens,
                record.completion_tokens,
                record.error_message,
                record.error_code,
                record.provider_error_class.value,
                record.quality_tag.value if record.quality_tag else None,
                record.template_id,
                record.template_version,
                record.attempt_count,
                int(record.repair_attempted),
                int(record.fallback_used),
                record.client,
                record.session,
                record.tags,
                record.request_id,
                json.dumps(meta) if meta is not None else None,
            ),
        )
        conn.commit()
        return int(cur.lastrowid)

    def list_logs(self, conn: sqlite3.Connection, limit: int = 100, offset: int = 0) -> list[InteractionLogRead]:
        rows = conn.execute(
            """
            SELECT id, trace_id, created_at, status, model_id, rendered_prompt, raw_output, formatted_output,
                   response_format, latency_ms, error_message, quality_tag, template_id, template_version,
                   client, session, tags
            FROM interactions
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
        return [self._row_to_read(r) for r in rows]

    def list_failures(self, conn: sqlite3.Connection, limit: int = 100, offset: int = 0) -> list[InteractionLogRead]:
        rows = conn.execute(
            """
            SELECT id, trace_id, created_at, status, model_id, rendered_prompt, raw_output, formatted_output,
                   response_format, latency_ms, error_message, quality_tag, template_id, template_version,
                   client, session, tags
            FROM interactions
            WHERE status = 'failure'
            ORDER BY id DESC
            LIMIT ? OFFSET ?
            """,
            (limit, offset),
        ).fetchall()
        return [self._row_to_read(r) for r in rows]

    def metrics(self, conn: sqlite3.Connection) -> dict[str, Any]:
        total = conn.execute("SELECT COUNT(*) FROM interactions").fetchone()[0]
        failures = conn.execute("SELECT COUNT(*) FROM interactions WHERE status = 'failure'").fetchone()[0]
        row = conn.execute(
            "SELECT AVG(latency_ms) FROM interactions WHERE latency_ms IS NOT NULL"
        ).fetchone()
        avg_latency = float(row[0]) if row[0] is not None else 0.0
        qrows = conn.execute(
            "SELECT quality_tag, COUNT(*) FROM interactions WHERE quality_tag IS NOT NULL GROUP BY quality_tag"
        ).fetchall()
        quality_dist = {r[0]: r[1] for r in qrows}
        mrows = conn.execute(
            "SELECT model_id, COUNT(*) FROM interactions GROUP BY model_id"
        ).fetchall()
        per_model = {r[0]: r[1] for r in mrows}
        fmt_fail = conn.execute(
            "SELECT COUNT(*) FROM interactions WHERE json_validation_ok = 0"
        ).fetchone()[0]
        repair_ct = conn.execute(
            "SELECT COUNT(*) FROM interactions WHERE repair_attempted = 1"
        ).fetchone()[0]
        return {
            "total_requests": total,
            "failures": failures,
            "avg_latency_ms": round(avg_latency, 3),
            "quality_distribution": quality_dist,
            "requests_by_model": per_model,
            "format_validation_failures": fmt_fail,
            "repair_attempts_logged": repair_ct,
        }

    @staticmethod
    def _row_to_read(r: sqlite3.Row) -> InteractionLogRead:
        return InteractionLogRead(
            id=r["id"],
            trace_id=r["trace_id"],
            created_at=r["created_at"],
            status=r["status"],
            model_id=r["model_id"],
            rendered_prompt=r["rendered_prompt"],
            raw_output=r["raw_output"],
            formatted_output=r["formatted_output"],
            response_format=r["response_format"],
            latency_ms=r["latency_ms"],
            error_message=r["error_message"],
            quality_tag=r["quality_tag"],
            template_id=r["template_id"],
            template_version=r["template_version"],
            client=r["client"],
            session=r["session"],
            tags=r["tags"],
        )
