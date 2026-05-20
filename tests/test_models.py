from datetime import datetime, timezone
from core.models import TokenUsage, Session, DailyStats


def test_token_usage_addition():
    a = TokenUsage(input_tokens=100, output_tokens=50, cache_read_input_tokens=10, cache_creation_input_tokens=5)
    b = TokenUsage(input_tokens=200, output_tokens=30, cache_read_input_tokens=0, cache_creation_input_tokens=20)
    result = a + b
    assert result.input_tokens == 300
    assert result.output_tokens == 80
    assert result.cache_read_input_tokens == 10
    assert result.cache_creation_input_tokens == 25


def test_token_usage_total():
    u = TokenUsage(input_tokens=100, output_tokens=50, cache_read_input_tokens=10, cache_creation_input_tokens=5)
    assert u.total() == 165


def test_session_display_name_defaults_to_uuid():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name=None,
    )
    assert s.display_name == "abc-123"


def test_session_display_name_uses_custom():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name="My Project",
    )
    assert s.display_name == "My Project"


def test_session_duration_seconds():
    started = datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc)
    updated = datetime(2026, 5, 20, 10, 30, tzinfo=timezone.utc)
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=started,
        status="ended",
        custom_name=None,
        updated_at=updated,
    )
    assert s.duration_seconds == 1800.0


def test_daily_stats_default_usage():
    d = DailyStats(date="2026-05-20")
    assert d.usage.total() == 0
    assert d.session_count == 0
