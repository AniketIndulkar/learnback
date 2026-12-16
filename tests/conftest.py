import subprocess
from pathlib import Path

import pytest


def _git(root: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    _git(root, "init", "-b", "main")
    _git(root, "config", "user.email", "test@example.com")
    _git(root, "config", "user.name", "Test")
    (root / "README.md").write_text("hello\n")
    _git(root, "add", ".")
    _git(root, "commit", "-m", "init")
    return root


@pytest.fixture
def learn_home(tmp_path: Path, monkeypatch) -> Path:
    home = tmp_path / "learn-home"
    monkeypatch.setenv("LEARN_HOME", str(home))
    return home


@pytest.fixture
def initialized_repo(git_repo: Path) -> Path:
    (git_repo / ".learn").mkdir()
    return git_repo


class CliResult:
    def __init__(self, exit_code: int, stdout: str):
        self.exit_code = exit_code
        self.stdout = stdout


@pytest.fixture
def run_cli(monkeypatch):
    import contextlib
    import io
    import sys

    from learnback import cli

    def _run(args: list[str], cwd: Path, stdin: str = "") -> CliResult:
        monkeypatch.chdir(cwd)
        monkeypatch.setattr(sys, "stdin", io.StringIO(stdin))
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            try:
                code = cli.main(args)
            except SystemExit as e:  # argparse errors
                code = e.code if isinstance(e.code, int) else 1
        return CliResult(code or 0, out.getvalue())

    return _run


@pytest.fixture
def packet_repo(initialized_repo: Path) -> Path:
    import shutil

    dest = initialized_repo / ".learn" / "main"
    dest.mkdir(parents=True)
    shutil.copy(Path(__file__).parent / "fixtures" / "packet_valid.json", dest / "packet.json")
    return initialized_repo
