from app.schemas.enums import QualityTag
from app.services.quality_service import QualityService


def test_quality_empty_bad() -> None:
    q = QualityService()
    assert q.classify("") == QualityTag.bad
    assert q.classify(None) == QualityTag.bad


def test_quality_hedge_uncertain() -> None:
    q = QualityService(min_chars=5)
    assert q.classify("I don't know about that topic really") == QualityTag.uncertain
