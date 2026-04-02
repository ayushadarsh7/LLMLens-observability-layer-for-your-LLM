from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from app.core.config import Settings

logger = logging.getLogger(__name__)

_VAR = re.compile(r"\{\{\s*(\w+)\s*\}\}")


@dataclass(frozen=True)
class PromptTemplate:
    template_id: str
    version: str
    description: str
    system: str | None
    user_template: str
    variables_required: list[str]


@dataclass
class RenderedPrompt:
    user_text: str
    system_instruction: str | None
    template_id: str | None
    template_version: str | None


class PromptService:
    """Load versioned JSON templates from prompts_dir."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._root = Path(settings.prompts_dir)
        self._by_id_ver: dict[tuple[str, str], PromptTemplate] = {}
        self._load_all()

    def _load_all(self) -> None:
        self._by_id_ver.clear()
        if not self._root.is_dir():
            logger.warning("Prompts dir missing: %s", self._root)
            return
        for path in sorted(self._root.glob("*.json")):
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
                tid = str(data["id"])
                ver = str(data["version"])
                tpl = PromptTemplate(
                    template_id=tid,
                    version=ver,
                    description=str(data.get("description", "")),
                    system=data.get("system"),
                    user_template=str(data["user_template"]),
                    variables_required=list(data.get("variables_required", [])),
                )
                self._by_id_ver[(tid, ver)] = tpl
            except Exception:  # noqa: BLE001
                logger.exception("Failed to load prompt file %s", path)

    def list_catalog(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for (_tid, _ver), tpl in sorted(self._by_id_ver.items(), key=lambda x: (x[0][0], x[0][1])):
            keys = set(tpl.variables_required)
            for m in _VAR.findall(tpl.user_template):
                keys.add(m)
            out.append(
                {
                    "id": tpl.template_id,
                    "version": tpl.version,
                    "description": tpl.description,
                    "variables": sorted(keys),
                }
            )
        return out

    def _resolve_template(self, template_id: str, version: str | None) -> PromptTemplate:
        if version:
            key = (template_id, version)
            if key not in self._by_id_ver:
                raise KeyError(f"Unknown template {template_id} version {version}")
            return self._by_id_ver[key]
        versions = [v for (tid, v) in self._by_id_ver if tid == template_id]
        if not versions:
            raise KeyError(f"Unknown template id '{template_id}'")
        best = sorted(versions)[-1]
        return self._by_id_ver[(template_id, best)]

    def render(
        self,
        *,
        template_id: str | None,
        template_version: str | None,
        template_variables: dict[str, Any],
        raw_prompt: str | None,
    ) -> RenderedPrompt:
        if template_id:
            tpl = self._resolve_template(template_id, template_version)
            missing = [k for k in tpl.variables_required if k not in template_variables]
            if missing:
                raise ValueError(f"Missing template variables: {missing}")
            user = tpl.user_template
            for name, val in template_variables.items():
                user = user.replace("{{" + name + "}}", str(val))
            unresolved = _VAR.findall(user)
            if unresolved:
                raise ValueError(f"Unresolved placeholders: {sorted(set(unresolved))}")
            return RenderedPrompt(
                user_text=user,
                system_instruction=tpl.system,
                template_id=tpl.template_id,
                template_version=tpl.version,
            )
        return RenderedPrompt(
            user_text=(raw_prompt or "").strip(),
            system_instruction=None,
            template_id=None,
            template_version=None,
        )
