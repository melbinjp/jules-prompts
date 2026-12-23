import io
import json

import pytest
from conftest import sh, sw_commit_fix, sw_to_work

from lair import hooks
from lair.hooks import View


@pytest.mark.parametrize("cmd", [
    "git commit --no-verify -m x", "git commit -n -m x", "git -c core.hooksPath=/dev/null commit",
    "git push --force origin task/t1", "git push origin main", "claude --dangerously-skip-permissions",
])
def test_shell_bypasses_blocked(cmd):
    assert hooks.check_shell(cmd)


@pytest.mark.parametrize("cmd", ["git commit -m 'fix add'", "python -m pytest", "git push origin task/t1",
                                 "cat AGENTS.md", "echo ok > out.txt", "grep x .github/workflows/gates.yml > /tmp/o"])
def test_ordinary_shell_allowed(cmd):
    assert hooks.check_shell(cmd) is None  # no false positives on reads and redirects


def test_only_five_advisory_patterns():
    assert len(hooks.BYPASS) == 5 and "ADVISORY" in hooks.__doc__


@pytest.fixture
def dev(ws, monkeypatch):
    monkeypatch.setenv("LAIR_DEV", "1")
    monkeypatch.setenv("LAIR_HOME", str(ws.home))
    monkeypatch.setenv("LAIR_ROSTER", str(ws.roster_path))


def test_edit_protected_denied_claude_format(ws, repo, dev, monkeypatch, capsys):
    payload = {"tool_name": "Edit", "cwd": str(repo), "tool_input": {"file_path": str(repo / ".github/workflows/gates.yml")}}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    hooks.agent_hook("claude", "pretool")
    assert json.loads(capsys.readouterr().out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_state_edits_denied(ws, repo):
    v = View.of(ws)
    assert hooks.check_edit(str(ws.home / "state.db"), v)
    assert hooks.check_edit(str(repo / "app.py"), v) is None


def test_cursor_shell_format(ws, repo, dev, monkeypatch, capsys):
    payload = {"hook_event_name": "beforeShellExecution", "command": "git commit --no-verify", "workspace_roots": [str(repo)]}
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(payload)))
    hooks.agent_hook("cursor", "pretool")
    assert json.loads(capsys.readouterr().out)["permission"] == "deny"


def test_stop_blocks_until_verified(ws, repo):
    sw_to_work(ws, repo)
    assert "lair verify" in hooks.stop({}, View.of(ws))
    sw_commit_fix(repo); ws.verify("t1")
    assert hooks.stop({}, View.of(ws)) is None


def test_stop_gives_up_after_five(ws, repo):
    sw_to_work(ws, repo)
    for _ in range(5):
        assert hooks.stop({}, View.of(ws))
    assert hooks.stop({}, View.of(ws)) is None


def test_pretool_hook_fails_closed(monkeypatch, capsys):
    monkeypatch.setattr("sys.stdin", io.StringIO("{not json"))
    hooks.agent_hook("claude", "pretool")
    assert json.loads(capsys.readouterr().out)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_git_pre_commit_blocks_main_and_protected(repo):
    assert hooks.git_pre_commit(str(repo)) == 1
    sh(repo, "git", "switch", "-qc", "task/x")
    (repo / "AGENTS.md").write_text("weakened"); sh(repo, "git", "add", "AGENTS.md")
    assert hooks.git_pre_commit(str(repo)) == 1
