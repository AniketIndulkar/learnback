"""`learn init`: opt a repository into capture."""
import json
from pathlib import Path

from .packet import ensure_learn_gitignore

GITATTRIBUTES_LINE = ".learn/** linguist-generated=true"
DEFAULT_CONFIG = {"allowed_domains": [], "extra_patterns": [], "base_branch": None}


def init_repo(root: Path) -> list[str]:
    actions: list[str] = []
    learn_dir = root / ".learn"
    if not learn_dir.is_dir():
        learn_dir.mkdir()
        actions.append("created .learn/ (capture is now on for this repo)")
    config = learn_dir / "config"
    if not config.exists():
        config.write_text(json.dumps(DEFAULT_CONFIG, indent=2) + "\n")
        actions.append("created .learn/config (redaction rules, base branch)")
    if ensure_learn_gitignore(root):
        actions.append("created .learn/.gitignore (agent drafts are never committed)")
    attrs = root / ".gitattributes"
    existing = attrs.read_text() if attrs.exists() else ""
    if GITATTRIBUTES_LINE not in existing.splitlines():
        prefix = "" if not existing or existing.endswith("\n") else "\n"
        attrs.write_text(existing + prefix + GITATTRIBUTES_LINE + "\n")
        actions.append("marked .learn/ as generated in .gitattributes (collapsed in PR diffs)")
    return actions
