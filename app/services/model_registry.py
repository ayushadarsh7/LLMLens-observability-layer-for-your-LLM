from __future__ import annotations

from app.core.config import Settings


class ModelRegistry:
    """Resolves and validates Gemini model ids (allowlist)."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._allow = settings.allowed_models_set()

    @property
    def allowed_models(self) -> set[str]:
        return set(self._allow)

    def assert_allowed(self, model_id: str) -> None:
        if model_id not in self._allow:
            raise ValueError(f"Model '{model_id}' is not in allowlist. Configure GEMINI_MODEL_ALLOWLIST or use an allowed id.")

    def resolve_primary(self, requested: str | None) -> str:
        mid = (requested or self._settings.default_model).strip()
        self.assert_allowed(mid)
        return mid

    def fallback_chain(self, primary: str) -> list[str]:
        chain = []
        for m in (primary, self._settings.fallback_model, self._settings.escalation_model):
            if m and m not in chain and m in self._allow:
                chain.append(m)
        if primary not in chain:
            chain.insert(0, primary)
        return chain

    def escalation_model(self) -> str:
        return self._settings.escalation_model
