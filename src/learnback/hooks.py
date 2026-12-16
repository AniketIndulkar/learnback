"""Claude Code hook handlers. Cheap, LLM-free, and silent outside initialized repos."""
import json
from pathlib import Path

from . import capture
from .context_text import DECISION_LOGGING_INSTRUCTIONS
from .repo import is_initialized, repo_root

_EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
_PROMPT_MAX = 2000
_SNIPPET_MAX = 500


def _stdout(resp) -> str:
    if isinstance(resp, dict):
        return str(resp.get("stdout") or resp.get("output") or "")
    return "" if resp is None else str(resp)


def _post_tool_event(payload: dict) -> dict | None:
    tool = payload.get("tool_name")
    tin = payload.get("tool_input") or {}
    if tool in _EDIT_TOOLS:
        return {"type": "file_change", "tool": tool, "path": tin.get("file_path") or tin.get("notebook_path")}
    if tool == "Bash":
        return {"type": "command", "command": str(tin.get("command", ""))[:_SNIPPET_MAX],
                "output": _stdout(payload.get("tool_response"))[:_SNIPPET_MAX]}
    if tool == "WebFetch":
        return {"type": "doc_read", "url": tin.get("url")}
    if tool == "WebSearch":
        return {"type": "doc_read", "query": tin.get("query")}
    return None


def handle_hook(event: str, payload: dict, cwd: Path) -> str | None:
    root = repo_root(Path(payload.get("cwd") or cwd))
    if root is None or not is_initialized(root):
        return None
    sid = str(payload.get("session_id") or "unknown")

    if event == "session-start":
        capture.prune_old()
        capture.ensure_session(sid, root)
        return json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart",
                                                  "additionalContext": DECISION_LOGGING_INSTRUCTIONS}})
    if event == "user-prompt":
        sid = capture.ensure_session(sid, root)
        capture.append_event(sid, {"type": "prompt", "text": str(payload.get("prompt", ""))[:_PROMPT_MAX]})
    elif event == "post-tool":
        ev = _post_tool_event(payload)
        if ev:
            sid = capture.ensure_session(sid, root)
            capture.append_event(sid, ev)
    elif event == "pre-compact":
        sid = capture.ensure_session(sid, root)
        capture.append_event(sid, {"type": "compaction", "transcript_path": payload.get("transcript_path")})
    return None
