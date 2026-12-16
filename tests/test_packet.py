import copy
import json
from pathlib import Path

from learnback.packet import finalize_packet, validate_packet
from learnback.render import render_markdown

FIXTURE = Path(__file__).parent / "fixtures" / "packet_valid.json"


def load() -> dict:
    return json.loads(FIXTURE.read_text())


def write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def test_valid_fixture_passes():
    assert validate_packet(load()) == []


def test_rejects_person_fields():
    p = load()
    p["meta"]["novelty"] = "high"
    assert any("novelty" in e for e in validate_packet(p))


def test_rejects_bad_trace_and_dangling_ref():
    p = load()
    next(q for q in p["questions"] if q["kind"] == "trace")["answer_index"] = 9
    next(q for q in p["questions"] if q["kind"] == "concept")["concept_id"] = "nope"
    errs = validate_packet(p)
    assert any("answer_index" in e for e in errs) and any("nope" in e for e in errs)


def test_rejects_duplicate_question_ids_and_missing_reference():
    p = load()
    p["questions"][1]["id"] = p["questions"][0]["id"]
    del p["questions"][2]["reference_answer"]
    errs = validate_packet(p)
    assert any("duplicate" in e for e in errs) and any("reference_answer" in e for e in errs)


def test_rejects_non_dict():
    assert validate_packet([]) != []  # type: ignore[arg-type]


def test_finalize_redacts_llm_written_secret(initialized_repo):
    p = load()
    p["decisions"][0]["why"] += " token=abcdef123456"
    write(initialized_repo / ".learn/main/packet.json", p)
    res = finalize_packet(initialized_repo, "main")
    assert res.errors == []
    assert "abcdef123456" not in (initialized_repo / ".learn/main/packet.json").read_text()
    assert "abcdef123456" not in res.md_path.read_text()
    assert res.report.counts["secret_assignment"] == 1


def test_render_hides_answers_and_is_deterministic():
    p = load()
    md = render_markdown(p)
    assert md == render_markdown(copy.deepcopy(p))
    for heading in ["# main", "## Concepts", "## End-to-end path", "## Decisions", "## Walkthrough"]:
        assert heading in md
    assert "Pin the leaf certificate" in md and "3 questions" in md
    for q in p["questions"]:
        if "reference_answer" in q:
            assert q["reference_answer"] not in md


def test_finalize_invalid_writes_nothing(initialized_repo):
    write(initialized_repo / ".learn/main/packet.json", {"meta": {}})
    res = finalize_packet(initialized_repo, "main")
    assert res.errors and res.md_path is None
    assert not (initialized_repo / ".learn/main/packet.md").exists()


def test_finalize_missing_packet(initialized_repo):
    assert finalize_packet(initialized_repo, "main").errors


def test_cli_packet_finalize(initialized_repo, run_cli):
    write(initialized_repo / ".learn/main/packet.json", load())
    r = run_cli(["packet", "finalize"], cwd=initialized_repo)
    assert r.exit_code == 0 and "packet.md" in r.stdout
    write(initialized_repo / ".learn/main/packet.json", {"meta": {}})
    assert run_cli(["packet", "finalize"], cwd=initialized_repo).exit_code == 1
