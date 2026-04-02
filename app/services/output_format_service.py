from __future__ import annotations

import json
import re
from typing import Any

import jsonschema

from app.schemas.enums import ResponseFormat


class FormattedOutput:
    def __init__(
        self,
        formatted_text: str | None,
        parsed_json: dict[str, Any] | None,
        valid: bool,
        validation_error: str | None = None,
    ) -> None:
        self.formatted_text = formatted_text
        self.parsed_json = parsed_json
        self.valid = valid
        self.validation_error = validation_error


class OutputFormatService:
    def process(
        self,
        raw: str | None,
        response_format: ResponseFormat,
        json_schema: dict[str, Any] | None,
    ) -> FormattedOutput:
        if raw is None:
            return FormattedOutput("", None, False, "empty model output")

        text = raw.strip()
        if response_format == ResponseFormat.plain_text:
            return FormattedOutput(text or None, None, bool(text))

        if response_format == ResponseFormat.markdown:
            return FormattedOutput(text or None, None, bool(text))

        if response_format == ResponseFormat.json_object:
            cleaned = self._strip_json_fence(text)
            try:
                data = json.loads(cleaned)
            except json.JSONDecodeError as e:
                return FormattedOutput(None, None, False, f"invalid JSON: {e}")
            if not isinstance(data, dict):
                return FormattedOutput(None, None, False, "JSON root must be an object")
            if json_schema:
                try:
                    jsonschema.validate(instance=data, schema=json_schema)
                except jsonschema.ValidationError as e:
                    return FormattedOutput(cleaned, data, False, str(e.message))
            return FormattedOutput(cleaned, data, True)

        return FormattedOutput(text, None, bool(text))

    @staticmethod
    def _strip_json_fence(s: str) -> str:
        m = re.match(r"^\s*```(?:json)?\s*\n?(.*?)\n?```\s*$", s, re.DOTALL | re.IGNORECASE)
        if m:
            return m.group(1).strip()
        return s
