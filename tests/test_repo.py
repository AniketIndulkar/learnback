import subprocess

from learnback import paths
from learnback.repo import branch_slug, current_branch, repo_root


def test_branch_slug_strips_prefix_and_slashes():
    assert branch_slug("feature/pki-cert-pinning", "abc1234def") == "pki-cert-pinning"
    assert branch_slug("fix/Login Crash#12", "abc1234def") == "login-crash-12"


def test_branch_slug_detached():
    assert branch_slug(None, "abc1234def") == "detached-abc1234"


def test_branch_slug_unicode_and_empty():
    assert branch_slug("feature/ü", "abc1234def") == "branch"
    assert len(branch_slug("feature/" + "a" * 200, "abc1234def")) == 60


def test_repo_root_and_branch(git_repo):
    (git_repo / "sub").mkdir()
    assert repo_root(git_repo / "sub") == git_repo.resolve()
    assert current_branch(git_repo) == "main"


def test_detached_head(git_repo):
    subprocess.run(["git", "-C", str(git_repo), "checkout", "--detach"], check=True, capture_output=True)
    assert current_branch(git_repo) is None


def test_repo_root_outside_git(tmp_path):
    assert repo_root(tmp_path) is None


def test_learn_home_env(learn_home):
    assert paths.learn_home() == learn_home
