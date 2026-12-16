"""Packet schema validation and finalize (validate -> redact -> write json + md)."""
import json
from dataclasses import dataclass
from pathlib import Path

from .redact import RedactionReport, load_config, redact_obj
from .render import render_markdown

FORBIDDEN_META_KEYS = {"novelty", "est_minutes", "author", "score", "debt"}
_META_KEYS = ("slug", "branch", "commit_sha", "generated_at", "agent")
_RESOURCE_KINDS = {"session_doc", "reference", "code"}
_QUESTION_KINDS = {"trace", "decision", "concept"}


@dataclass
class FinalizeResult:
    errors: list[str]
    report: RedactionReport | None = None
    md_path: Path | None = None


def _is_str(v) -> bool:
    return isinstance(v, str) and v.strip() != ""


def _str_list(v) -> bool:
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _require(errs: list[str], where: str, obj: dict, keys: tuple[str, ...]) -> None:
    for k in keys:
        if not _is_str(obj.get(k)):
            errs.append(f"{where}: missing or empty '{k}'")


def _list_of_dicts(errs: list[str], data: dict, key: str) -> list[dict]:
    items = data.get(key)
    if not isinstance(items, list):
        errs.append(f"{key}: must be a list")
        return []
    good = []
    for i, item in enumerate(items):
        if isinstance(item, dict):
            good.append(item)
        else:
            errs.append(f"{key}[{i}]: must be an object")
    return good


def validate_packet(data: dict) -> list[str]:
    if not isinstance(data, dict):
        return ["packet: must be a JSON object"]
    errs: list[str] = []

    meta = data.get("meta")
    if not isinstance(meta, dict):
        errs.append("meta: must be an object")
    else:
        _require(errs, "meta", meta, _META_KEYS)
        for k in sorted(FORBIDDEN_META_KEYS & meta.keys()):
            errs.append(f"meta: '{k}' is person-specific and must not be committed")

    concept_ids = set()
    for i, c in enumerate(_list_of_dicts(errs, data, "concepts")):
        where = f"concepts[{i}]"
        _require(errs, where, c, ("id", "name", "explanation", "why_needed"))
        if c.get("id") in concept_ids:
            errs.append(f"{where}: duplicate concept id '{c.get('id')}'")
        concept_ids.add(c.get("id"))
        if not _str_list(c.get("aliases", [])):
            errs.append(f"{where}: 'aliases' must be a list of strings")
        if not _str_list(c.get("code_pointers", [])):
            errs.append(f"{where}: 'code_pointers' must be a list of strings")
        resources = c.get("resources", [])
        if not isinstance(resources, list):
            errs.append(f"{where}: 'resources' must be a list")
            resources = []
        for j, r in enumerate(resources):
            if not isinstance(r, dict) or not _is_str(r.get("title")) or r.get("kind") not in _RESOURCE_KINDS:
                errs.append(f"{where}.resources[{j}]: needs 'title' and 'kind' in {sorted(_RESOURCE_KINDS)}")

    steps = set()
    for i, s in enumerate(_list_of_dicts(errs, data, "codebase_path")):
        _require(errs, f"codebase_path[{i}]", s, ("step", "role"))
        steps.add(s.get("step"))
        if not _str_list(s.get("files", [])):
            errs.append(f"codebase_path[{i}]: 'files' must be a list of strings")

    decision_ids = set()
    for i, d in enumerate(_list_of_dicts(errs, data, "decisions")):
        where = f"decisions[{i}]"
        _require(errs, where, d, ("id", "choice", "why"))
        if d.get("id") in decision_ids:
            errs.append(f"{where}: duplicate decision id '{d.get('id')}'")
        decision_ids.add(d.get("id"))
        alts = d.get("alternatives")
        if not isinstance(alts, list) or not all(
                isinstance(a, dict) and _is_str(a.get("option")) and _is_str(a.get("cost")) for a in alts):
            errs.append(f"{where}: 'alternatives' must be a list of {{option, cost}}")

    seen = set()
    for i, q in enumerate(_list_of_dicts(errs, data, "questions")):
        where = f"questions[{i}]"
        _require(errs, where, q, ("id", "prompt", "explanation"))
        qid = q.get("id")
        if qid in seen:
            errs.append(f"{where}: duplicate question id '{qid}'")
        seen.add(qid)
        kind = q.get("kind")
        if kind not in _QUESTION_KINDS:
            errs.append(f"{where}: 'kind' must be one of {sorted(_QUESTION_KINDS)}")
        if kind == "trace":
            opts = q.get("options")
            if not _str_list(opts) or len(opts) < 2:
                errs.append(f"{where}: trace question needs options (at least 2)")
            idx = q.get("answer_index")
            if not isinstance(idx, int) or isinstance(idx, bool) or not (0 <= idx < len(opts or [])):
                errs.append(f"{where}: trace question needs a valid answer_index")
        elif kind in ("decision", "concept") and not _is_str(q.get("reference_answer")):
            errs.append(f"{where}: {kind} question needs reference_answer")
        if "concept_id" in q and q["concept_id"] not in concept_ids:
            errs.append(f"{where}: concept_id '{q['concept_id']}' does not match any concept")
        if "decision_id" in q and q["decision_id"] not in decision_ids:
            errs.append(f"{where}: decision_id '{q['decision_id']}' does not match any decision")
        if "step" in q and q["step"] not in steps:
            errs.append(f"{where}: step '{q['step']}' does not match any codebase_path step")
    return errs


DRAFT_NAME = ".draft.json"
LEARN_GITIGNORE_LINE = "**/.draft.json"


def ensure_learn_gitignore(root: Path) -> bool:
    """Keep agent drafts (unredacted) out of git. Returns True if the file was changed."""
    gi = Path(root) / ".learn" / ".gitignore"
    existing = gi.read_text() if gi.exists() else ""
    if LEARN_GITIGNORE_LINE in existing.splitlines():
        return False
    gi.parent.mkdir(parents=True, exist_ok=True)
    prefix = "" if not existing or existing.endswith("\n") else "\n"
    gi.write_text(existing + prefix + LEARN_GITIGNORE_LINE + "\n")
    return True


def finalize_packet(root: Path, slug: str) -> FinalizeResult:
    """Validate the agent's draft (or an existing packet), redact, re-validate, then publish."""
    pdir = Path(root) / ".learn" / slug
    ensure_learn_gitignore(root)
    draft, pfile = pdir / DRAFT_NAME, pdir / "packet.json"
    source = draft if draft.exists() else pfile
    try:
        data = json.loads(source.read_text())
    except FileNotFoundError:
        return FinalizeResult([f"no draft at .learn/{slug}/{DRAFT_NAME}"])
    except ValueError as e:
        return FinalizeResult([f"{source.name} is not valid JSON: {e}"])
    errors = validate_packet(data)
    if errors:
        return FinalizeResult(errors)
    clean, report = redact_obj(data, load_config(root))
    errors = [f"after redaction: {e}" for e in validate_packet(clean)]
    if errors:
        return FinalizeResult(errors + ["redaction changed ids or references; reword them so they are not secret-like"])
    pfile.write_text(json.dumps(clean, indent=2, sort_keys=True, ensure_ascii=False) + "\n")
    md_path = pdir / "packet.md"
    md_path.write_text(render_markdown(clean))
    draft.unlink(missing_ok=True)
    return FinalizeResult([], report, md_path)
