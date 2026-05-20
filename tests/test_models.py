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


def test_session_is_subagent_false_for_uuid():
    s = Session(
        session_id="abc12345-0000-0000-0000-000000000000",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
    )
    assert s.is_subagent is False


def test_session_is_subagent_true_for_agent_prefix():
    s = Session(
        session_id="agent-ab89ba68b1adea1ca",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
    )
    assert s.is_subagent is True


def test_session_display_name_falls_back_to_auto_name():
    s = Session(
        session_id="agent-ab89ba68b1adea1ca",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
        auto_name="Implement Task 1: Set up project",
    )
    assert s.display_name == "Implement Task 1: Set up project"


def test_session_custom_name_overrides_auto_name():
    s = Session(
        session_id="agent-ab89ba68b1adea1ca",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name="My Custom Name",
        auto_name="Auto Name",
    )
    assert s.display_name == "My Custom Name"


def test_session_parent_session_id_stored():
    s = Session(
        session_id="agent-abc123",
        pid=None, cwd="", started_at=datetime.now(timezone.utc),
        status="ended", custom_name=None,
        parent_session_id="parent-uuid-1234",
    )
    assert s.parent_session_id == "parent-uuid-1234"


def test_session_model_field_stored():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name=None,
        model="claude-sonnet-4-6",
    )
    assert s.model == "claude-sonnet-4-6"


def test_session_model_field_defaults_to_none():
    s = Session(
        session_id="abc-123",
        pid=None,
        cwd="/home/user",
        started_at=datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc),
        status="ended",
        custom_name=None,
    )
    assert s.model is None
