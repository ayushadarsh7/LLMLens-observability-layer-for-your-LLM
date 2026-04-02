import pytest

from app.schemas.enums import ResponseFormat
from app.services.output_format_service import OutputFormatService


def test_json_validates_against_schema() -> None:
    fmt = OutputFormatService()
    schema = {"type": "object", "properties": {"a": {"type": "integer"}}, "required": ["a"]}
    out = fmt.process('{"a": 1}', ResponseFormat.json_object, schema)
    assert out.valid
    assert out.parsed_json == {"a": 1}


def test_json_fence_stripped() -> None:
    fmt = OutputFormatService()
    raw = '```json\n{"b": true}\n```'
    out = fmt.process(raw, ResponseFormat.json_object, None)
    assert out.valid
    assert out.parsed_json == {"b": True}


def test_json_invalid() -> None:
    fmt = OutputFormatService()
    out = fmt.process("not json", ResponseFormat.json_object, None)
    assert not out.valid


@pytest.mark.parametrize(
    "raw,rf,ok",
    [
        ("hello", ResponseFormat.plain_text, True),
        ("", ResponseFormat.plain_text, False),
    ],
)
def test_plain(raw: str, rf: ResponseFormat, ok: bool) -> None:
    fmt = OutputFormatService()
    assert fmt.process(raw, rf, None).valid is ok
