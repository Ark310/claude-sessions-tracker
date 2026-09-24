from datetime import datetime, timedelta, timezone
from pathlib import Path
from core.models import Session, TokenUsage
from core.store import SessionStore


def _days_ago(n: int) -> str:
    """UTC date n days before now, so period tests do not depend on when they run."""
    return (datetime.now(timezone.utc) - timedelta(days=n)).strftime("%Y-%m-%d")


def _make_session(session_id: str, status: str = "ended", input_tokens: int = 100, started_day: str = "2026-05-20") -> Session:
    started_at = datetime.fromisoformat(f"{started_day}T10:00:00+00:00")
    return Session(
        session_id=session_id,
        pid=None,
        cwd="C:\\Users\\test",
        started_at=started_at,
        status=status,
        custom_name=None,
        usage=TokenUsage(input_tokens=input_tokens, output_tokens=50),
        updated_at=started_at,
        message_count=5,
    )


def test_update_and_get_sessions(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123"), _make_session("xyz-456", status="active")])
    ids = {s.session_id for s in store.get_all_sessions()}
    assert "abc-123" in ids
    assert "xyz-456" in ids


def test_set_custom_name_persists(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123")])
    store.set_custom_name("abc-123", "My Session")
    result = {s.session_id: s for s in store.get_all_sessions()}
    assert result["abc-123"].display_name == "My Session"


def test_custom_name_survives_reload(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123")])
    store.set_custom_name("abc-123", "Renamed")
    store.update_sessions([_make_session("abc-123")])
    result = {s.session_id: s for s in store.get_all_sessions()}
    assert result["abc-123"].custom_name == "Renamed"


def test_remove_session(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([_make_session("abc-123"), _make_session("xyz-456")])
    store.remove_session("abc-123")
    ids = {s.session_id for s in store.get_all_sessions()}
    assert "abc-123" not in ids
    assert "xyz-456" in ids


def test_active_session_count(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([
        _make_session("a", status="active"),
        _make_session("b", status="active"),
        _make_session("c", status="ended"),
    ])
    assert store.get_active_session_count() == 2


def test_get_daily_stats(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([
        _make_session("a", input_tokens=100, started_day=_days_ago(1)),
        _make_session("b", input_tokens=200, started_day=_days_ago(1)),
        _make_session("c", input_tokens=50, started_day=_days_ago(2)),
    ])
    stats = store.get_daily_stats(days=30)
    by_date = {s.date: s for s in stats}
    assert by_date[_days_ago(1)].usage.input_tokens == 300
    assert by_date[_days_ago(2)].usage.input_tokens == 50


def test_get_sessions_for_period(tmp_path):
    store = SessionStore(db_path=tmp_path / "tracker.db")
    store.update_sessions([
        _make_session("a", started_day=_days_ago(1)),
        _make_session("b", started_day=_days_ago(5)),
        _make_session("c", started_day=_days_ago(50)),
    ])
    result = store.get_sessions_for_period(days=7)
    ids = {s.session_id for s in result}
    assert "a" in ids
    assert "b" in ids
    assert "c" not in ids
