import base64
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lair.watchdog import check_repo  # noqa: E402

SHA = "a" * 40


def b64(s):
    return {"content": base64.b64encode(s.encode()).decode()}


def healthy(overrides=None):
    data = {
        "repos/o/r/rules/branches/main": [
            {"type": "deletion"}, {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {"require_code_owner_review": True}},
            {"type": "required_status_checks", "parameters": {"required_status_checks": [
                {"context": c} for c in ["gate / verify", "gate / secrets / gitleaks",
                                         "gate / self-check / no-silent-exits", "evidence / verify"]]}}],
        "repos/o/r/contents/.github/workflows/gates.yml":
            b64(f"uses: melbinjp/quality-gates/.github/workflows/gate-node.yml@{SHA}\n"),
        "repos/o/r/contents/.github/CODEOWNERS": b64("/.github/ @melbinjp\n"),
        "repos/o/r/contents/AGENTS.md": b64("<!-- quality-gates:contract:begin v1 -->\n"),
        "repos/o/r/actions/workflows/gates.yml/runs?branch=main&per_page=1":
            {"workflow_runs": [{"conclusion": "success"}]},
    }
    data.update(overrides or {})

    def fetch(path):
        if path not in data or data[path] is None:
            raise RuntimeError("404")
        return data[path]
    return fetch


def test_healthy_repo_has_no_findings():
    assert check_repo(healthy(), "o", "r", SHA) == []


def test_detects_weakened_protections():
    f = check_repo(healthy({
        "repos/o/r/rules/branches/main": [{"type": "deletion"}],
        "repos/o/r/contents/.github/workflows/gates.yml":
            b64("uses: melbinjp/quality-gates/.github/workflows/gate-node.yml@v1\n  continue-on-error: true\n"),
        "repos/o/r/contents/.github/CODEOWNERS": None,
        "repos/o/r/actions/workflows/gates.yml/runs?branch=main&per_page=1":
            {"workflow_runs": [{"conclusion": "failure"}]},
    }), "o", "r", SHA)
    text = "\n".join(f)
    for needle in ["pull_request", "required checks missing", "not pinned", "hides failures",
                   "CODEOWNERS", "failure"]:
        assert needle in text, needle


def test_detects_stale_pin():
    f = check_repo(healthy({"repos/o/r/contents/.github/workflows/gates.yml":
                            b64(f"uses: x/quality-gates/.github/workflows/gate-python.yml@{'b'*40}\n")}), "o", "r", SHA)
    assert any("expected aaaaaaaaaaaa" in x for x in f)
