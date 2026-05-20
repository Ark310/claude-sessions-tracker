import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from .models import Session, TokenUsage

CLAUDE_DIR = Path.home() / ".claude"


def parse_session_file(path: Path) -> Optional[Session]:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        started_at = datetime.fromtimestamp(data["startedAt"] / 1000, tz=timezone.utc)
        updated_at = datetime.fromtimestamp(
            data.get("updatedAt", data["startedAt"]) / 1000, tz=timezone.utc
        )
        status = "active" if data.get("status") in ("busy", "idle") else "ended"
        return Session(
            session_id=data["sessionId"],
            pid=data.get("pid"),
            cwd=data.get("cwd", ""),
            started_at=started_at,
            status=status,
            custom_name=None,
            updated_at=updated_at,
        )
    except Exception:
        return None


def extract_agent_info(jsonl_path: Path) -> tuple[Optional[str], Optional[str]]:
    parent_session_id: Optional[str] = None
    auto_name: Optional[str] = None
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if parent_session_id is None:
                        sid = obj.get("sessionId")
                        if sid:
                            parent_session_id = sid
                    if auto_name is None and obj.get("type") == "user":
                        content = obj.get("message", {}).get("content", "")
                        if isinstance(content, str) and content.strip():
                            first_line = content.strip().split("\n")[0]
                            auto_name = first_line[:60].strip(" #*`")  # strip markdown/code-fence decoration
                        elif isinstance(content, list):
                            for block in content:
                                if isinstance(block, dict) and block.get("type") == "text":
                                    text = block.get("text", "")
                                    if text.strip():
                                        first_line = text.strip().split("\n")[0]
                                        auto_name = first_line[:60].strip(" #*`")  # strip markdown/code-fence decoration
                                        break
                    if parent_session_id is not None and auto_name is not None:
                        break
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return parent_session_id, auto_name


def parse_token_usage(jsonl_path: Path) -> tuple[TokenUsage, int, Optional[str]]:
    usage = TokenUsage()
    message_count = 0
    model: Optional[str] = None
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if obj.get("type") == "assistant":
                        msg = obj.get("message", {})
                        u = msg.get("usage", {})
                        if u:
                            usage.input_tokens += u.get("input_tokens", 0)
                            usage.output_tokens += u.get("output_tokens", 0)
                            usage.cache_read_input_tokens += u.get("cache_read_input_tokens", 0)
                            usage.cache_creation_input_tokens += u.get("cache_creation_input_tokens", 0)
                            message_count += 1
                        if model is None:
                            model = msg.get("model") or None
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return usage, message_count, model


def extract_session_timestamps(
    jsonl_path: Path,
) -> tuple[Optional[datetime], Optional[datetime]]:
    first_ts: Optional[datetime] = None
    last_ts: Optional[datetime] = None
    try:
        with open(jsonl_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    ts_str = obj.get("timestamp")
                    if ts_str:
                        ts = datetime.fromisoformat(ts_str.replace("Z", "+00:00"))
                        if first_ts is None:
                            first_ts = ts
                        last_ts = ts
                except (json.JSONDecodeError, ValueError):
                    continue
    except OSError:
        pass
    return first_ts, last_ts


def load_cwd_map_from_history(history_path: Optional[Path] = None) -> dict[str, str]:
    path = history_path or (CLAUDE_DIR / "history.jsonl")
    cwd_map: dict[str, str] = {}
    if not path.exists():
        return cwd_map
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    sid = obj.get("sessionId")
                    project = obj.get("project")
                    if sid and project:
                        cwd_map[sid] = project
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return cwd_map


def _build_jsonl_index(projects_dir: Path) -> dict[str, Path]:
    """Maps session_id → JSONL path for all sessions in projects_dir."""
    index: dict[str, Path] = {}
    if not projects_dir.exists():
        return index
    for project_dir in projects_dir.iterdir():
        if not project_dir.is_dir():
            continue
        for jsonl_file in project_dir.glob("*.jsonl"):
            index[jsonl_file.stem] = jsonl_file
    return index


def find_jsonl_for_session(
    session_id: str, projects_dir: Optional[Path] = None
) -> Optional[Path]:
    base = projects_dir or (CLAUDE_DIR / "projects")
    if not base.exists():
        return None
    for project_dir in base.iterdir():
        if not project_dir.is_dir():
            continue
        candidate = project_dir / f"{session_id}.jsonl"
        if candidate.exists():
            return candidate
    return None


def load_all_sessions(
    sessions_dir: Optional[Path] = None,
    projects_dir: Optional[Path] = None,
    history_path: Optional[Path] = None,
) -> list[Session]:
    sessions: list[Session] = []
    seen_ids: set[str] = set()
    sessions_dir = sessions_dir or (CLAUDE_DIR / "sessions")
    projects_dir = projects_dir or (CLAUDE_DIR / "projects")
    cwd_map = load_cwd_map_from_history(history_path)
    index = _build_jsonl_index(projects_dir)

    if sessions_dir.exists():
        for path in sessions_dir.glob("*.json"):
            session = parse_session_file(path)
            if session is None or session.session_id in seen_ids:
                continue
            jsonl_path = index.get(session.session_id)
            if jsonl_path:
                usage, msg_count, model = parse_token_usage(jsonl_path)
                session.usage = usage
                session.message_count = msg_count
                session.model = model
            sessions.append(session)
            seen_ids.add(session.session_id)

    if projects_dir.exists():
        for project_dir in projects_dir.iterdir():
            if not project_dir.is_dir():
                continue
            for jsonl_file in project_dir.glob("*.jsonl"):
                session_id = jsonl_file.stem
                if session_id in seen_ids:
                    continue
                usage, msg_count, model = parse_token_usage(jsonl_file)
                first_ts, last_ts = extract_session_timestamps(jsonl_file)
                stat = jsonl_file.stat()
                started_at = first_ts or datetime.fromtimestamp(stat.st_ctime, tz=timezone.utc)
                updated_at = last_ts or datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc)
                cwd = cwd_map.get(session_id, str(project_dir.name))
                parent_session_id: Optional[str] = None
                auto_name: Optional[str] = None
                if session_id.startswith("agent-"):
                    parent_session_id, auto_name = extract_agent_info(jsonl_file)
                session = Session(
                    session_id=session_id,
                    pid=None,
                    cwd=cwd,
                    started_at=started_at,
                    status="ended",
                    custom_name=None,
                    usage=usage,
                    updated_at=updated_at,
                    message_count=msg_count,
                    parent_session_id=parent_session_id,
                    auto_name=auto_name,
                    model=model,
                )
                sessions.append(session)
                seen_ids.add(session_id)

    return sessions
