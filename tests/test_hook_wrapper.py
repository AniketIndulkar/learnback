"""M7: plugin hooks must find `learn` even when it is not on PATH, and never fail the session."""
import json
import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
WRAPPER = ROOT / "plugin/hooks/run-learn.sh"
BARE_PATH = "/usr/bin:/bin"
STUB = '#!/bin/sh\nprintf "%s|" "$@"\ncat\nexit 7\n'


def make_stub(directory: Path) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    stub = directory / "learn"
    stub.write_text(STUB)
    stub.chmod(0o755)
    return stub


def run(event: str, cwd: Path, home: Path, **env) -> subprocess.CompletedProcess:
    home.mkdir(exist_ok=True)
    return subprocess.run(["/bin/sh", str(WRAPPER), event], cwd=cwd, input="PAYLOAD", capture_output=True, text=True,
                          env={"PATH": BARE_PATH, "HOME": str(home), **env})


def test_finds_learn_in_pipx_dir_off_path(initialized_repo, tmp_path):
    home = tmp_path / "my home"
    make_stub(home / ".local/bin")
    r = run("post-tool", initialized_repo, home)
    assert (r.returncode, r.stdout, r.stderr) == (0, "hook|post-tool|PAYLOAD", "")


def test_prefers_path_and_honours_pipx_bin_dir(initialized_repo, tmp_path):
    on_path, pipx = make_stub(tmp_path / "onpath"), make_stub(tmp_path / "pipx")
    on_path.write_text("#!/bin/sh\necho from-path\n")
    pipx.write_text("#!/bin/sh\necho from-pipx\n")
    home = tmp_path / "home"
    assert run("post-tool", initialized_repo, home, PIPX_BIN_DIR=str(pipx.parent)).stdout == "from-pipx\n"
    assert run("post-tool", initialized_repo, home, PIPX_BIN_DIR=str(pipx.parent),
               PATH=f"{on_path.parent}:{BARE_PATH}").stdout == "from-path\n"


def test_session_start_puts_learn_on_path_for_bash_tool(initialized_repo, tmp_path):
    home, env_file = tmp_path / "my home", tmp_path / "env.sh"
    make_stub(home / ".local/bin")
    run("session-start", initialized_repo, home, CLAUDE_ENV_FILE=str(env_file))
    found = subprocess.run(["/bin/sh", "-c", '. "$1"; command -v learn', "sh", str(env_file)], capture_output=True,
                           text=True, env={"PATH": BARE_PATH, "HOME": str(home)}).stdout.strip()
    assert found == str(home / ".local/bin/learn")


def test_session_start_leaves_env_alone_when_not_opted_in(git_repo, tmp_path):
    home, env_file = tmp_path / "home", tmp_path / "env.sh"
    make_stub(home / ".local/bin")
    run("session-start", git_repo, home, CLAUDE_ENV_FILE=str(env_file))
    assert not env_file.exists()


@pytest.mark.skipif(any(os.path.exists(f"{d}/learn") for d in ("/opt/homebrew/bin", "/usr/local/bin")),
                    reason="a system-wide learn is installed")
def test_missing_learn_warns_once_and_only_in_opted_in_repos(initialized_repo, tmp_path):
    home = tmp_path / "home"
    r = run("session-start", initialized_repo, home)
    assert r.returncode == 0 and "pipx install" in json.loads(r.stdout)["systemMessage"]
    for event, cwd in (("post-tool", initialized_repo), ("session-start", tmp_path)):
        quiet = run(event, cwd, home)
        assert (quiet.returncode, quiet.stdout, quiet.stderr) == (0, "", "")
