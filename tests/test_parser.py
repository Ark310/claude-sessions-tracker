import json
from datetime import datetime, timezone
from pathlib import Path
import pytest
from core.parser import (
    parse_session_file,
    parse_token_usage,
    extract_session_timestamps,
    load_cwd_map_from_history,
    extract_agent_info,
)


def _write_session_json(path: Path, pid: int, session_id: str, cwd: str, started_ms: int, status: str = "busy"):
    path.write_text(json.dumps({
        "pid": pid,
        "sessionId": session_id,
        "cwd": cwd,
        "startedAt": started_ms,
        "updatedAt": started_ms + 60_000,
        "status": status,
    }))


def _write_jsonl(path: Path, messages: list):
    path.write_text("\n".join(json.dumps(m) for m in messages))


def test_parse_session_file_active(tmp_path):
    f = tmp_path / "1234.json"
    _write_session_json(f, pid=1234, session_id="abc-123", cwd="C:\\Users\\test", started_ms=1_700_000_000_000)
    session = parse_session_file(f)
    assert session is not None
    assert session.session_id == "abc-123"
    assert session.pid == 1234
    assert session.cwd == "C:\\Users\\test"
    assert session.status == "active"


def test_parse_session_file_invalid(tmp_path):
    f = tmp_path / "bad.json"
    f.write_text("not json")
    assert parse_session_file(f) is None


def test_parse_token_usage(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "user", "timestamp": "2026-05-20T10:00:00Z", "message": {}},
        {"type": "assistant", "message": {"model": "claude-sonnet-4-6", "usage": {
            "input_tokens": 100, "output_tokens": 50,
            "cache_read_input_tokens": 10, "cache_creation_input_tokens": 5,
        }}},
        {"type": "assistant", "message": {"model": "claude-sonnet-4-6", "usage": {
            "input_tokens": 200, "output_tokens": 30,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        }}},
    ]
    _write_jsonl(f, messages)
    usage, msg_count, model = parse_token_usage(f)
    assert usage.input_tokens == 300
    assert usage.output_tokens == 80
    assert usage.cache_read_input_tokens == 10
    assert usage.cache_creation_input_tokens == 5
    assert msg_count == 2
    assert model == "claude-sonnet-4-6"


def test_parse_token_usage_missing_file(tmp_path):
    usage, count, model = parse_token_usage(tmp_path / "nonexistent.jsonl")
    assert usage.total() == 0
    assert count == 0
    assert model is None


def test_parse_token_usage_no_model_field(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "assistant", "message": {"usage": {
            "input_tokens": 50, "output_tokens": 10,
            "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0,
        }}},
    ]
    _write_jsonl(f, messages)
    usage, msg_count, model = parse_token_usage(f)
    assert usage.input_tokens == 50
    assert model is None


def test_extract_session_timestamps(tmp_path):
    f = tmp_path / "session.jsonl"
    messages = [
        {"type": "user", "timestamp": "2026-05-20T10:00:00Z"},
        {"type": "assistant", "timestamp": "2026-05-20T10:01:00Z"},
        {"type": "user", "timestamp": "2026-05-20T10:05:00Z"},
    ]
    _write_jsonl(f, messages)
    first, last = extract_session_timestamps(f)
    assert first == datetime(2026, 5, 20, 10, 0, tzinfo=timezone.utc)
    assert last == datetime(2026, 5, 20, 10, 5, tzinfo=timezone.utc)


def test_load_cwd_map_from_history(tmp_path):
    f = tmp_path / "history.jsonl"
    entries = [
        {"display": "/foo", "timestamp": 1000, "project": "C:\\Users\\test", "sessionId": "abc-123"},
        {"display": "/bar", "timestamp": 2000, "project": "C:\\Users\\work", "sessionId": "xyz-456"},
    ]
    f.write_text("\n".join(json.dumps(e) for e in entries))
    result = load_cwd_map_from_history(f)
    assert result["abc-123"] == "C:\\Users\\test"
    assert result["xyz-456"] == "C:\\Users\\work"


def test_extract_agent_info(tmp_path):
    jsonl = tmp_path / "agent-abc123.jsonl"
    messages = [
        {
            "type": "user",
            "sessionId": "parent-uuid-1234",
            "message": {
                "role": "user",
                "content": "Implement Task 1: Set up project\n\nMore details here..."
            }
        },
        {
            "type": "assistant",
            "sessionId": "parent-uuid-1234",
            "message": {
                "role": "assistant",
                "usage": {
                    "input_tokens": 10,
                    "output_tokens": 5,
                    "cache_read_input_tokens": 0,
                    "cache_creation_input_tokens": 0
                }
            }
        }
    ]
    jsonl.write_text("\n".join(json.dumps(m) for m in messages) + "\n", encoding="utf-8")
    parent_sid, auto_name = extract_agent_info(jsonl)
    assert parent_sid == "parent-uuid-1234"
    assert auto_name == "Implement Task 1: Set up project"


def test_extract_agent_info_missing_file(tmp_path):
    parent_sid, auto_name = extract_agent_info(tmp_path / "nonexistent.jsonl")
    assert parent_sid is None
    assert auto_name is None


def test_extract_agent_info_list_content(tmp_path):
    jsonl = tmp_path / "agent-xyz.jsonl"
    jsonl.write_text(
        '{"type":"user","sessionId":"parent-uuid-5678","message":{"role":"user",'
        '"content":[{"type":"text","text":"Review spec compliance\\nDetails follow..."}]}}\n',
        encoding="utf-8",
    )
    parent_sid, auto_name = extract_agent_info(jsonl)
    assert parent_sid == "parent-uuid-5678"
    assert auto_name == "Review spec compliance"
