import json

from learnback.initcmd import init_repo


def test_init_creates_and_is_idempotent(git_repo):
    acts = init_repo(git_repo)
    cfg = json.loads((git_repo / ".learn" / "config").read_text())
    assert cfg == {"allowed_domains": [], "extra_patterns": [], "base_branch": None}
    assert ".learn/** linguist-generated=true" in (git_repo / ".gitattributes").read_text()
    assert acts and init_repo(git_repo) == []
    assert (git_repo / ".gitattributes").read_text().count("linguist-generated") == 1


def test_init_appends_to_existing_gitattributes(git_repo):
    (git_repo / ".gitattributes").write_text("*.png binary")
    init_repo(git_repo)
    assert (git_repo / ".gitattributes").read_text() == "*.png binary\n.learn/** linguist-generated=true\n"


def test_init_cli_outside_git(tmp_path, run_cli):
    r = run_cli(["init"], cwd=tmp_path)
    assert r.exit_code == 1 and "not a git repository" in r.stdout


def test_init_cli_prints_actions(git_repo, run_cli):
    r = run_cli(["init"], cwd=git_repo)
    assert r.exit_code == 0 and ".learn" in r.stdout
