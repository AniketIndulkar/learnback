"""`learn` command-line entry point."""
import argparse
import sys
from datetime import datetime, timezone
from pathlib import Path

import json

from . import capture, hooks
from .fragments import build_context, write_fragments
from .initcmd import init_repo
from .packet import finalize_packet
from .progress import ProgressStore
from .review import DEFAULT_LIMIT, plan_review
from .walk import plan_walk, record_answer, reveal_question, summarize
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
    return capture.ensure_session(f"manual-{rid}-{slug}", root)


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


def _require_initialized() -> Path | None:
    root = _initialized_root(Path.cwd())
    if root is None:
        print("this repo is not set up for Learnback; run `learn init` first")
    return root


def cmd_fragment_write(args: argparse.Namespace) -> int:
    root = _require_initialized()
    if root is None:
        return 1
    res = write_fragments(root)
    if not res.written:
        print("no new session capture for this branch")
    for path in res.written:
        print(f"wrote {path.relative_to(root)}")
    print(res.report.summary())
    return 0


def cmd_context(args: argparse.Namespace) -> int:
    root = _require_initialized()
    if root is None:
        return 1
    print(json.dumps(build_context(root), indent=2, ensure_ascii=False))
    return 0


def cmd_packet_finalize(args: argparse.Namespace) -> int:
    root = _require_initialized()
    if root is None:
        return 1
    res = finalize_packet(root, args.slug or _slug(root))
    if res.errors:
        print("packet.json has problems:")
        for e in res.errors:
            print(f"- {e}")
        return 1
    print(f"wrote {res.md_path.relative_to(root)}")
    print(res.report.summary())
    return 0


def cmd_practice(args: argparse.Namespace) -> int:
    """`learn walk ...` and `learn review ...`: they plan differently but reveal and record alike."""
    root = _require_initialized()
    if root is None:
        return 1
    store = ProgressStore()
    try:
        if args.action == "plan" and args.command == "review":
            out = plan_review(root, store, datetime.now(timezone.utc), args.limit)
        else:
            slug = args.slug or _slug(root)
            if args.action == "plan":
                out = plan_walk(root, store, slug)
            elif args.action == "reveal":
                out = reveal_question(root, slug, args.question)
            elif args.action == "record":
                record_answer(root, store, slug, args.question, args.result)
                out = {"recorded": args.question, "result": args.result}
            else:
                out = summarize(root, store, slug)
    except (FileNotFoundError, ValueError) as e:
        print(str(e))
        return 1
    print(json.dumps(out, indent=2, ensure_ascii=False))
    return 0


def _positive_int(value: str) -> int:
    n = int(value)
    if n < 1:
        raise argparse.ArgumentTypeError("must be 1 or more")
    return n


def _add_answer_parsers(sub, slug_required: bool) -> None:
    for name in ("reveal", "record"):
        p = sub.add_parser(name)
        p.add_argument("--slug", required=slug_required)
        p.add_argument("--question", required=True)
        if name == "record":
            p.add_argument("--result", required=True, choices=["correct", "partial", "missed"])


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

    frag = sub.add_parser("fragment", help="write redacted session fragments for this branch")
    frag_sub = frag.add_subparsers(dest="fragment_cmd", required=True)
    frag_sub.add_parser("write").set_defaults(func=cmd_fragment_write)

    pk = sub.add_parser("packet", help="validate, redact and render packet.json")
    pk_sub = pk.add_subparsers(dest="packet_cmd", required=True)
    fin = pk_sub.add_parser("finalize")
    fin.add_argument("--slug")
    fin.set_defaults(func=cmd_packet_finalize)

    walk = sub.add_parser("walk", help="walkthrough support (used by /learn-walk)")
    walk.set_defaults(func=cmd_practice)
    walk_sub = walk.add_subparsers(dest="action", required=True)
    for name in ("plan", "summary"):
        walk_sub.add_parser(name).add_argument("--slug")
    _add_answer_parsers(walk_sub, slug_required=False)

    review = sub.add_parser("review", help="spaced review across this repo's packets (used by /learn-review)")
    review.set_defaults(func=cmd_practice)
    review_sub = review.add_subparsers(dest="action", required=True)
    review_sub.add_parser("plan").add_argument("--limit", type=_positive_int, default=DEFAULT_LIMIT)
    _add_answer_parsers(review_sub, slug_required=True)

    sub.add_parser("context", help="print packet-build context as JSON").set_defaults(func=cmd_context)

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
