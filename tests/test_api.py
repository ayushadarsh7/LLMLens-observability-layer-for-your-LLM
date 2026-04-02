from __future__ import annotations

from app.schemas.enums import ProviderErrorClass
from app.schemas.execution import ExecutionResult
from app.services.gemini_adapter import GeminiModelAdapter


def test_health(client) -> None:
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_models_and_prompts(monkeypatch, tmp_path) -> None:
    import json
    from pathlib import Path

    p = Path(tmp_path) / "prompts"
    p.mkdir(parents=True, exist_ok=True)
    (p / "x.json").write_text(
        json.dumps(
            {
                "id": "x",
                "version": "1",
                "user_template": "Hi {{n}}",
                "variables_required": ["n"],
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setenv("PROMPTS_DIR", str(p))
    from app.core.config import get_settings

    get_settings.cache_clear()
    from app.main import app
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        m = c.get("/models")
        assert m.status_code == 200
        body = m.json()
        assert "default_model" in body
        assert "allowed_models" in body
        pr = c.get("/prompts")
        assert pr.status_code == 200
        assert any(x["id"] == "x" for x in pr.json())


def test_generate_logged(client, monkeypatch) -> None:
    def _fake_generate(
        self,
        *,
        model_id: str,
        user_text: str,
        system_instruction: str | None,
        response_format,
        json_schema=None,
    ):
        return ExecutionResult(
            text=f"echo:{user_text}",
            model_id=model_id,
            latency_ms=3,
            prompt_tokens=1,
            completion_tokens=2,
            provider_error_class=ProviderErrorClass.none,
            attempt_count=1,
        )

    monkeypatch.setattr(GeminiModelAdapter, "generate", _fake_generate)
    r = client.post("/generate", json={"prompt": "hello"})
    assert r.status_code == 200
    data = r.json()
    assert "echo:hello" in data["content"]
    logs = client.get("/logs")
    assert logs.status_code == 200
    assert len(logs.json()) >= 1
