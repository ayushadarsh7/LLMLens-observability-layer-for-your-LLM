from enum import StrEnum, auto


class ResponseFormat(StrEnum):
    plain_text = auto()
    markdown = auto()
    json_object = auto()


class InteractionStatus(StrEnum):
    success = auto()
    failure = auto()


class QualityTag(StrEnum):
    good = auto()
    bad = auto()
    uncertain = auto()


class ProviderErrorClass(StrEnum):
    none = auto()
    rate_limit = auto()
    timeout = auto()
    invalid_request = auto()
    provider_error = auto()
    unknown = auto()
