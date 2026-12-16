"""`learn` command-line entry point."""
import argparse
import sys
from pathlib import Path

import json

from . import capture, hooks
from .initcmd import init_repo
from .repo import branch_slug, current_branch, head_sha, is_initialized, repo_id, repo_root


def _initialized_root(cwd: Path) -> Path | None:
    root = repo_root(cwd)
    return root if root and is_initialized(root) else None


def _slug(root: Path) -> str:
    return branch_slug(current_branch(root), head_sha(root))


def _log_session(root: Path) -> str:
    rid, slug = repo_id(root), _slug(root)
    sid = capture.get_active(rid, slug)
    if sid and capture.capture_path(sid).exists():
        return sid
    sid = f"manual-{rid}-{slug}"
    capture.ensure_session(sid, root)
    return sid


def cmd_log(args: argparse.Namespace) -> int:
    root = _initialized_root(Path.cwd())
    if root is None:
        return 0
    sid = _log_session(root)
    if args.log_kind == "decision":
        event = {"type": "decision", "choice": args.choice, "alternatives": args.alternative or [],
                 "why": args.why, "files": args.file or []}
    else:
        event = {"type": "concept", "name": args.name, "why_needed": args.why_needed, "sources": args.source or []}
    capture.append_event(sid, event)
    return 0


def cmd_hook(args: argparse.Namespace) -> int:
    """Never fails: a hook must not break or slow the Claude Code session."""
    try:
        raw = sys.stdin.read()
        payload = json.loads(raw) if raw.strip() else {}
        if not isinstance(payload, dict):
            payload = {}
        out = hooks.handle_hook(args.event, payload, Path.cwd())
        if out:
            print(out)
    except BaseException:  # noqa: BLE001 - deliberate: hooks must always exit 0
        pass
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    root = repo_root(Path.cwd())
    if root is None:
        print("not a git repository")
        return 1
    actions = init_repo(root)
    for a in actions:
        print(a)
    if not actions:
        print(".learn/ already initialized")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="learn", description="Learning packets for AI-built code.")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("init", help="turn on capture for this repo").set_defaults(func=cmd_init)

    log = sub.add_parser("log", help="log a decision or concept (used by the agent)")
    log_sub = log.add_subparsers(dest="log_kind", required=True)
    d = log_sub.add_parser("decision")
    d.add_argument("--choice", required=True)
    d.add_argument("--alternative", action="append")
    d.add_argument("--why", required=True)
    d.add_argument("--file", action="append")
    c = log_sub.add_parser("concept")
    c.add_argument("--name", required=True)
    c.add_argument("--why-needed", required=True)
    c.add_argument("--source", action="append")
    log.set_defaults(func=cmd_log)

    hook = sub.add_parser("hook", help="Claude Code hook entrypoint (reads hook JSON on stdin)")
    hook.add_argument("event")
    hook.set_defaults(func=cmd_hook)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 0
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
