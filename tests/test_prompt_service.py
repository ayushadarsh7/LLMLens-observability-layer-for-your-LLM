from __future__ import annotations

import json
from pathlib import Path

from app.core.config import Settings
from app.services.prompt_service import PromptService


def test_render_template(tmp_path: Path) -> None:
    p = tmp_path / "prompts"
    p.mkdir()
    (p / "t.json").write_text(
        json.dumps(
            {
                "id": "t",
                "version": "1",
                "user_template": "Hello {{name}}",
                "variables_required": ["name"],
            }
        ),
        encoding="utf-8",
    )
    s = Settings(prompts_dir=str(p), gemini_api_key="x")
    svc = PromptService(s)
    r = svc.render(template_id="t", template_version=None, template_variables={"name": "Ada"}, raw_prompt=None)
    assert r.user_text == "Hello Ada"
    assert r.template_id == "t"
