"""Tests for init_project.py and generated quality gate runners."""

from __future__ import annotations

import ast
import hashlib
import importlib.util
import json
import os
import shutil
import subprocess  # noqa: S404  # justify: Run CLI tools and generated scripts under test.
import sys
from pathlib import Path
from typing import Any

import pytest
import tomllib

INIT_SCRIPT = Path(__file__).resolve().parent / "init_project.py"

# Build banned privacy tokens dynamically to avoid false scanner hits.
BANNED_PRIVACY_TOKENS: tuple[str, ...] = (
    "workspace_" + "mel" + "bin",
    "_pos" + "itioning",
    "c:\\" + "clients",
    "c:/" + "clients",
    "mel" + "bin",
    "la" + "ir",
)

# Build dummy secret samples dynamically to avoid literal secret hits.
DUMMY_SECRETS: list[tuple[str, str]] = [
    ("private-key-header", "-----BEGIN " + "RSA PRIVATE KEY-----"),
    ("aws-access-key", "AKIA" + "IOSFODNN7EXAMPLE"),
    (
        "aws-secret-key",
        "aws_sec" + 'ret_access_key = "' + "wJalrXUtnFEMI/K7MDENG/bPxRfiCYEXAMPLEKEY" + '"',
    ),
    ("postgres-uri", "postgres://" + "admin:Sup3rS3cretPass@db.example.com:5432/app"),
    ("mongodb-srv-uri", "mongodb+srv://" + "user:Sup3rS3cretPass@cluster0.example.net/db"),
    (
        "jwt-token",
        "eyJ"
        + "hbGciOiJIUzI1NiJ9."
        + "eyJ"
        + "zdWIiOiIxMjM0NTY3ODkwIn0."
        + "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJV_adQssw5c",
    ),
    ("google-api-key", "AIza" + "SyDaGmWKa4JsXZ-HjGw7ISLn_3namBGew123"),
    ("huggingface-token", "hf_" + "abcdefghijklmnopqrstuvwxyz1234"),
    ("gitlab-token", "glpat-" + "1234567890abcdefghij"),
    ("stripe-live-key", "sk_live_" + "1234567890abcdefghij1234"),
    ("npm-token", "npm_" + "1234567890abcdefghij1234"),
    ("sk-api-key", "sk-" + "1234567890abcdef1234567890"),
    ("github-token-classic", "ghp_" + "1234567890abcdefghij1234567890"),
    ("github-pat", "github_pat_" + "1234567890abcdefghij123456"),
    ("slack-token", "xox" + "b-1234567890-1234567890-abcdefgh"),
    ("hardcoded-bearer-token", "Bearer " + "AbCdEf1234567890GhIjKlMnOpQrSt"),
    ("hardcoded-api-key-assign", "API_" + 'KEY = "' + "real_prod_9f8e7d6c5b4a3210" + '"'),
    (
        "placeholder-then-real",
        "API_"
        + 'KEY = "changeme_first" # API_'
        + 'KEY = "'
        + "real_prod_9f8e7d6c5b4a3210"
        + '"',
    ),
    ("middle-000-and-test", "API_" + 'KEY = "' + "prod_000_test_9f8e7d6c5b4a" + '"'),
]


def build_python_tool_env(
    *,
    with_git_identity: bool = False,
    strip_ci: bool = False,
) -> dict[str, str]:
    """Return environment with active Python tools on PATH and optional git identity."""
    env = os.environ.copy()
    py_dir = str(Path(sys.executable).parent)
    scripts_dir = str(Path(sys.executable).parent / "Scripts")
    existing = env.get("PATH", "")
    env["PATH"] = f"{py_dir}{os.pathsep}{scripts_dir}{os.pathsep}{existing}"
    if strip_ci:
        env.pop("CI", None)
    if with_git_identity:
        env["GIT_AUTHOR_NAME"] = "Test User"
        env["GIT_COMMITTER_NAME"] = "Test User"
        env["GIT_AUTHOR_EMAIL"] = "test@example.com"
        env["GIT_COMMITTER_EMAIL"] = "test@example.com"
        env["GIT_CONFIG_COUNT"] = "2"
        env["GIT_CONFIG_KEY_0"] = "user.name"
        env["GIT_CONFIG_VALUE_0"] = "Test User"
        env["GIT_CONFIG_KEY_1"] = "user.email"
        env["GIT_CONFIG_VALUE_1"] = "test@example.com"
    return env


def run_init_cli(
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run init_project.py with the given arguments."""
    return subprocess.run(  # noqa: S603  # justify: Execute init_project.py CLI in test.
        [sys.executable, str(INIT_SCRIPT), *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def run_verify_script(
    repo: Path,
    *args: str,
    cwd: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run scripts/verify.py inside a generated repository."""
    return subprocess.run(  # noqa: S603  # justify: Execute generated verify.py in test.
        [sys.executable, str(repo / "scripts" / "verify.py"), *args],
        cwd=cwd or repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def run_tool(
    cmd: list[str],
    cwd: Path,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run an external tool command with resolved executable path."""
    resolved = shutil.which(cmd[0], path=(env or os.environ).get("PATH"))
    full_cmd = [resolved or cmd[0], *cmd[1:]]
    return subprocess.run(  # noqa: S603  # justify: Execute verified dev tool command in test.
        full_cmd,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def run_git(
    repo: Path,
    *args: str,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    """Run a git command inside a repository."""
    git_bin = shutil.which("git")
    assert git_bin is not None, "git executable is required for tests"
    return subprocess.run(  # noqa: S603  # justify: Execute resolved git binary in test.
        [git_bin, *args],
        cwd=repo,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )


def read_gate_json(repo: Path) -> dict[str, object]:
    """Parse and return .gate-tier.json as a dictionary."""
    data = json.loads((repo / ".gate-tier.json").read_text(encoding="utf-8"))
    assert isinstance(data, dict)
    return data


def load_verify_module(repo: Path) -> Any:
    """Load generated scripts/verify.py as a Python module for unit checks."""
    verify_path = repo / "scripts" / "verify.py"
    spec = importlib.util.spec_from_file_location("generated_verify_test", verify_path)
    assert spec is not None and spec.loader is not None
    verify_mod = importlib.util.module_from_spec(spec)
    sys.modules["generated_verify_test"] = verify_mod
    try:
        spec.loader.exec_module(verify_mod)
    finally:
        sys.modules.pop("generated_verify_test", None)
    return verify_mod


def iter_repo_text_files(repo: Path) -> list[Path]:
    """Return generated files in repo, plus pre-commit hook when present."""
    skip_dirs = {
        ".ruff_cache",
        ".pytest_cache",
        ".mypy_cache",
        "__pycache__",
        "target",
        "node_modules",
    }
    files: list[Path] = []
    for path in sorted(repo.rglob("*")):
        if not path.is_file():
            continue
        if any(part in skip_dirs for part in path.parts):
            continue
        if ".git" in path.parts:
            if path.parts[-3:] == (".git", "hooks", "pre-commit"):
                files.append(path)
            continue
        files.append(path)
    return files


def assert_lf_only(path: Path) -> None:
    """Assert that a file uses LF line endings with no CRLF bytes."""
    raw = path.read_bytes()
    assert b"\r\n" not in raw, f"CRLF line ending found in {path}"


def assert_no_banned_privacy_tokens(text: str, label: str) -> None:
    """Assert that text contains no banned owner or workspace tokens."""
    lowered = text.lower()
    for token in BANNED_PRIVACY_TOKENS:
        assert token not in lowered, f"Banned token {token!r} found in {label}"


def write_lf(path: Path, text: str) -> None:
    """Write UTF-8 text with LF line endings to path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)


def update_gate_verify_sha(repo: Path) -> None:
    """Update verify_sha256 in .gate-tier.json to match scripts/verify.py."""
    gate_path = repo / ".gate-tier.json"
    data = json.loads(gate_path.read_text(encoding="utf-8"))
    verify_sha = hashlib.sha256((repo / "scripts" / "verify.py").read_bytes()).hexdigest()
    data["verify_sha256"] = verify_sha
    write_lf(gate_path, json.dumps(data, indent=2) + "\n")


@pytest.mark.parametrize("stack", ["python", "ts", "rust"])
def test_init_stack_configs_and_artifacts(tmp_path: Path, stack: str) -> None:
    """Verify init creates v2 stack configs, Commit-0 starters, and hooks."""
    repo = tmp_path / f"repo-{stack}"
    proc = run_init_cli("init", str(repo), "--stack", stack, "--tier", "standard", "--no-commit")
    assert proc.returncode == 0, proc.stderr + proc.stdout

    verify_path = repo / "scripts" / "verify.py"
    assert verify_path.is_file()
    ast.parse(verify_path.read_text(encoding="utf-8"), filename=str(verify_path))
    expected_sha = hashlib.sha256(verify_path.read_bytes()).hexdigest()

    gate = read_gate_json(repo)
    assert gate["schema_version"] == 2
    assert gate["template_version"] == "2.0.0"
    assert gate["verify_sha256"] == expected_sha
    assert gate["stack"] == stack
    assert gate["tier"] == "standard"
    assert gate["isolated"] is False
    assert gate["coverage_floor"] == 70
    history = gate["history"]
    assert isinstance(history, list) and len(history) == 1

    ci_text = (repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "actions/checkout@11bd7190" in ci_text
    assert "actions/setup-python@a26af69b" in ci_text
    assert "permissions:" in ci_text
    assert "contents: read" in ci_text
    assert "timeout-minutes: 10" in ci_text
    assert "concurrency:" in ci_text
    assert 'CI: "true"' in ci_text
    assert "GATE_TIER: standard" in ci_text
    for forbidden in (
        "continue-on-error",
        "|| true",
        "|| exit 0",
        "--passWithNoTests",
        "--exit-zero",
        "always()",
        "set +e",
    ):
        assert forbidden not in ci_text

    codeowners_text = (repo / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    assert "/.gate-tier.json @owners" in codeowners_text
    assert "/scripts/verify.py @owners" in codeowners_text
    assert "/.github/ @owners" in codeowners_text

    if stack == "python":
        assert "python scripts/verify.py" in ci_text
        pyproject_text = (repo / "pyproject.toml").read_text(encoding="utf-8")
        assert "fail_under" not in pyproject_text
        pyproject = tomllib.loads(pyproject_text)
        assert "build-system" in pyproject
        assert "project" in pyproject
        assert "dependency-groups" in pyproject
        ruff_lint = pyproject["tool"]["ruff"]["lint"]
        for code in ("E722", "F", "B", "UP", "SIM", "BLE", "S", "I"):
            assert code in ruff_lint["select"]
        assert ruff_lint["per-file-ignores"]["tests/*"] == ["S101"]
        assert pyproject["tool"]["mypy"]["strict"] is True
        assert pyproject["tool"]["mypy"]["mypy_path"] == "src"
        pytest_opts = pyproject["tool"]["pytest"]["ini_options"]
        assert "testpaths" in pytest_opts
        assert pytest_opts["pythonpath"] == ["src"]
        assert "--basetemp=.pytest_cache/tmp" in pytest_opts["addopts"]
        assert (repo / "src" / "repo_python" / "__init__.py").is_file()
        assert (repo / "tests" / "__init__.py").is_file()
        assert (repo / "tests" / "test_smoke.py").is_file()
        assert "/pyproject.toml @owners" in codeowners_text
    elif stack == "ts":
        assert "actions/setup-node@49933ea5" in ci_text
        assert "npm ci" in ci_text
        assert "npm install" in ci_text
        assert "python3 scripts/verify.py" in ci_text
        tsconfig = json.loads((repo / "tsconfig.json").read_text(encoding="utf-8"))
        opts = tsconfig["compilerOptions"]
        assert opts["strict"] is True
        assert opts["noUncheckedIndexedAccess"] is True
        assert opts["noImplicitReturns"] is True
        assert opts["allowJs"] is True
        pkg = json.loads((repo / "package.json").read_text(encoding="utf-8"))
        assert "devDependencies" in pkg
        assert pkg["scripts"]["verify"] == "python3 scripts/verify.py"
        for script_name in ("lint", "typecheck", "test"):
            assert script_name in pkg["scripts"]
        assert (repo / "eslint.config.mjs").is_file()
        assert (repo / "src" / "index.mjs").is_file()
        assert (repo / "tests" / "smoke.test.mjs").is_file()
        for owner_line in (
            "/tsconfig.json @owners",
            "/eslint.config.mjs @owners",
            "/package.json @owners",
        ):
            assert owner_line in codeowners_text
    else:
        assert "rustup" in ci_text
        assert "clippy,rustfmt" in ci_text
        assert "cargo-llvm-cov" not in ci_text
        assert "python3 scripts/verify.py" in ci_text
        cargo = tomllib.loads((repo / "Cargo.toml").read_text(encoding="utf-8"))
        clippy = cargo["lints"]["clippy"]
        assert clippy["all"] == "deny"
        assert clippy["unwrap_used"] == "deny"
        assert clippy["expect_used"] == "deny"
        assert "allow-unwrap-in-tests = true" in (repo / "clippy.toml").read_text(encoding="utf-8")
        assert (repo / "src" / "lib.rs").is_file()
        assert "/Cargo.toml @owners" in codeowners_text
        assert "/clippy.toml @owners" in codeowners_text

    gitignore_text = (repo / ".gitignore").read_text(encoding="utf-8")
    for expected in (
        "*.egg-info/",
        ".env",
        ".env.*",
        ".private-project",
        "__pycache__/",
        ".pytest_cache/",
        ".mypy_cache/",
        ".ruff_cache/",
        "node_modules/",
        "dist/",
        "build/",
        "target/",
    ):
        assert expected in gitignore_text

    gitattr_text = (repo / ".gitattributes").read_text(encoding="utf-8")
    assert "* text=auto eol=lf" in gitattr_text
    assert "*.sh text eol=lf" in gitattr_text

    bp_text = (repo / ".github" / "BRANCH_PROTECTION.md").read_text(encoding="utf-8")
    assert "required_status_checks" in bp_text

    acceptance_text = (repo / "ACCEPTANCE.md").read_text(encoding="utf-8")
    assert "--allow-missing-tools" not in acceptance_text
    for heading in (
        "Committed requirements",
        "Working hypotheses",
        "Delegated freedom",
        "Must fail loudly",
        "Out of scope",
        "Abuse cases & trust boundaries",
    ):
        assert heading in acceptance_text
    for expected_phrase in (
        "trust boundaries",
        "adversary abuse cases",
        "OWASP Secure Product Design",
        "not verified",
    ):
        assert expected_phrase in acceptance_text

    agents_text = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert len(agents_text.splitlines()) <= 22
    assert "ACCEPTANCE.md" in agents_text
    assert "python3 scripts/verify.py" in agents_text
    assert "python scripts/verify.py" in agents_text
    assert "upgrade-tier" not in agents_text
    for expected_phrase in (
        "refresh live primary standards",
        "not stale rules",
        "abuse case",
        "failure path",
        "brutally",
    ):
        assert expected_phrase in agents_text

    assert not (repo / ".private-project").exists()
    assert not (repo / (".la" + "ir-private")).exists()

    hook_path = repo / ".git" / "hooks" / "pre-commit"
    assert hook_path.is_file()
    hook_text = hook_path.read_text(encoding="utf-8")
    assert hook_text.startswith("#!/bin/sh\n")
    assert hook_text.index(".venv/Scripts/python.exe") < hook_text.index("python3")
    assert hook_text.index(".venv/bin/python") < hook_text.index("python3")

    for file_path in iter_repo_text_files(repo):
        assert_lf_only(file_path)
        assert_no_banned_privacy_tokens(
            file_path.read_text(encoding="utf-8"),
            str(file_path.relative_to(repo)),
        )


def test_rust_full_ci_includes_cargo_llvm_cov(tmp_path: Path) -> None:
    """Verify Rust CI workflow includes cargo-llvm-cov only on full tier."""
    repo = tmp_path / "rust-full"
    proc = run_init_cli("init", str(repo), "--stack", "rust", "--tier", "full", "--no-git")
    assert proc.returncode == 0, proc.stderr + proc.stdout
    ci_text = (repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert "cargo install cargo-llvm-cov --locked" in ci_text


@pytest.mark.parametrize("tier", ["basic", "standard", "full"])
def test_commit_zero_passes_for_python_tiers(tmp_path: Path, tier: str) -> None:
    """Verify Commit 0 passes verify, pre-commit, ruff, and mypy out of the box."""
    repo = tmp_path / f"commit0-{tier}"
    env = build_python_tool_env(with_git_identity=True)
    proc_init = run_init_cli("init", str(repo), "--stack", "python", "--tier", tier, env=env)
    assert proc_init.returncode == 0, proc_init.stderr + proc_init.stdout

    for check_proc in (
        run_verify_script(repo, env=env),
        run_verify_script(repo, "--pre-commit", env=env),
        run_tool(["ruff", "format", "--check", "."], repo, env=env),
        run_tool(["ruff", "check", "."], repo, env=env),
        run_tool(["mypy", "--strict", "."], repo, env=env),
    ):
        assert check_proc.returncode == 0, check_proc.stdout + check_proc.stderr


def test_commit_zero_git_modes_and_nested_repo(tmp_path: Path) -> None:
    """Verify Commit-0 auto-commit, --no-commit, --no-git, and nested git isolation."""
    env = build_python_tool_env(with_git_identity=True)

    auto_repo = tmp_path / "auto-commit"
    proc_auto = run_init_cli("init", str(auto_repo), "--stack", "python", "--tier", "basic", env=env)
    assert proc_auto.returncode == 0, proc_auto.stderr + proc_auto.stdout
    log_proc = run_git(auto_repo, "log", "-1", "--pretty=%s", env=env)
    assert log_proc.returncode == 0
    assert log_proc.stdout.strip() == "chore: initialize commit-0 quality gates"

    no_commit_repo = tmp_path / "no-commit"
    proc_no_commit = run_init_cli(
        "init", str(no_commit_repo), "--stack", "python", "--tier", "basic", "--no-commit", env=env
    )
    assert proc_no_commit.returncode == 0, proc_no_commit.stderr + proc_no_commit.stdout
    assert (no_commit_repo / ".git" / "hooks" / "pre-commit").is_file()
    assert run_git(no_commit_repo, "rev-parse", "--verify", "HEAD", env=env).returncode != 0

    no_git_repo = tmp_path / "no-git-repo"
    proc_no_git = run_init_cli(
        "init", str(no_git_repo), "--stack", "python", "--tier", "basic", "--no-git", env=env
    )
    assert proc_no_git.returncode == 0, proc_no_git.stderr + proc_no_git.stdout
    assert not (no_git_repo / ".git").exists()

    parent = tmp_path / "parent-repo"
    parent.mkdir()
    assert run_git(parent, "init", env=env).returncode == 0
    parent_hook = parent / ".git" / "hooks" / "pre-commit"
    write_lf(parent_hook, "# parent hook sentinel\n")
    child = parent / "nested-child"
    proc_nested = run_init_cli("init", str(child), "--stack", "python", "--tier", "basic", env=env)
    assert proc_nested.returncode == 0, proc_nested.stderr + proc_nested.stdout
    assert (child / ".git" / "hooks" / "pre-commit").is_file()
    assert parent_hook.read_text(encoding="utf-8") == "# parent hook sentinel\n"


@pytest.fixture(scope="module")
def shared_basic_secret_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create one reusable basic Python repo for secret-scan subprocess tests."""
    repo = tmp_path_factory.mktemp("shared-secret-repo") / "repo"
    env = build_python_tool_env(strip_ci=True)
    proc = run_init_cli(
        "init", str(repo), "--stack", "python", "--tier", "basic", "--no-git", env=env
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    return repo


@pytest.fixture(scope="module")
def shared_basic_ci_repo(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Create one reusable basic Python repo for CI-scan subprocess tests."""
    repo = tmp_path_factory.mktemp("shared-ci-repo") / "repo"
    env = build_python_tool_env(strip_ci=True)
    proc = run_init_cli(
        "init", str(repo), "--stack", "python", "--tier", "basic", "--no-git", env=env
    )
    assert proc.returncode == 0, proc.stderr + proc.stdout
    return repo


def test_init_isolated_and_privacy_across_all_stacks(tmp_path: Path) -> None:
    """Verify --isolated creates .private-project and emits no banned tokens."""
    init_source = INIT_SCRIPT.read_text(encoding="utf-8")
    assert_no_banned_privacy_tokens(init_source, "init_project.py")
    test_source = Path(__file__).read_text(encoding="utf-8")
    assert_no_banned_privacy_tokens(test_source, "test_init_project.py")

    for stack in ("python", "ts", "rust"):
        repo = tmp_path / f"iso-{stack}"
        proc = run_init_cli(
            "init", str(repo), "--stack", stack, "--tier", "basic", "--isolated", "--no-commit"
        )
        assert proc.returncode == 0, proc.stderr + proc.stdout
        gate = read_gate_json(repo)
        assert gate["isolated"] is True
        private_marker = repo / ".private-project"
        assert private_marker.is_file()
        assert private_marker.read_text(encoding="utf-8") == "isolated=true\n"
        assert not (repo / (".la" + "ir-private")).exists()
        for file_path in iter_repo_text_files(repo):
            assert_no_banned_privacy_tokens(
                file_path.read_text(encoding="utf-8"),
                f"{stack}:{file_path.relative_to(repo)}",
            )


def test_init_non_clobber_default_and_force_overwrite(tmp_path: Path) -> None:
    """Verify existing files stay untouched unless --force is passed."""
    repo = tmp_path / "existing-repo"
    repo.mkdir()
    acceptance = repo / "ACCEPTANCE.md"
    pyproject = repo / "pyproject.toml"
    write_lf(acceptance, "# Custom Acceptance\n")
    write_lf(pyproject, '[project]\nname = "custom"\n')

    proc_keep = run_init_cli("init", str(repo), "--stack", "python", "--tier", "basic", "--no-git")
    assert proc_keep.returncode == 0, proc_keep.stderr + proc_keep.stdout
    assert acceptance.read_text(encoding="utf-8") == "# Custom Acceptance\n"
    assert pyproject.read_text(encoding="utf-8") == '[project]\nname = "custom"\n'

    proc_force = run_init_cli(
        "init", str(repo), "--stack", "python", "--tier", "basic", "--no-git", "--force"
    )
    assert proc_force.returncode == 0, proc_force.stderr + proc_force.stdout
    assert "Committed requirements" in acceptance.read_text(encoding="utf-8")
    assert "E722" in pyproject.read_text(encoding="utf-8")


def test_upgrade_tier_python_and_rust_transitions(tmp_path: Path) -> None:
    """Verify tier upgrades update sha256, schema, and Rust coverage step."""
    py_repo = tmp_path / "upgrade-py"
    assert (
        run_init_cli("init", str(py_repo), "--stack", "python", "--tier", "basic", "--no-git").returncode
        == 0
    )

    app_py = py_repo / "app.py"
    app_content = "def ping() -> str:\n    return 'ok'\n"
    write_lf(app_py, app_content)
    acceptance_before = (py_repo / "ACCEPTANCE.md").read_text(encoding="utf-8")

    for target_tier, hist_len in (("standard", 2), ("full", 3)):
        proc = run_init_cli("upgrade-tier", str(py_repo), "--tier", target_tier)
        assert proc.returncode == 0, proc.stderr + proc.stdout
        gate = read_gate_json(py_repo)
        expected_sha = hashlib.sha256(
            (py_repo / "scripts" / "verify.py").read_bytes()
        ).hexdigest()
        assert gate["schema_version"] == 2
        assert gate["template_version"] == "2.0.0"
        assert gate["tier"] == target_tier
        assert gate["verify_sha256"] == expected_sha
        history = gate["history"]
        assert isinstance(history, list) and len(history) == hist_len
        assert f"GATE_TIER: {target_tier}" in (
            py_repo / ".github" / "workflows" / "ci.yml"
        ).read_text(encoding="utf-8")
        assert f'DEFAULT_TIER = "{target_tier}"' in (
            py_repo / "scripts" / "verify.py"
        ).read_text(encoding="utf-8")

    assert app_py.read_text(encoding="utf-8") == app_content
    assert (py_repo / "ACCEPTANCE.md").read_text(encoding="utf-8") == acceptance_before

    rust_repo = tmp_path / "upgrade-rust"
    assert (
        run_init_cli(
            "init", str(rust_repo), "--stack", "rust", "--tier", "standard", "--no-git"
        ).returncode
        == 0
    )
    ci_file = rust_repo / ".github" / "workflows" / "ci.yml"
    assert "cargo-llvm-cov" not in ci_file.read_text(encoding="utf-8")

    proc_rust_full = run_init_cli("upgrade-tier", str(rust_repo), "--tier", "full")
    assert proc_rust_full.returncode == 0, proc_rust_full.stderr + proc_rust_full.stdout
    assert "cargo-llvm-cov" in ci_file.read_text(encoding="utf-8")
    rust_gate_full = read_gate_json(rust_repo)
    assert rust_gate_full["verify_sha256"] == hashlib.sha256(
        (rust_repo / "scripts" / "verify.py").read_bytes()
    ).hexdigest()

    proc_rust_down = run_init_cli(
        "upgrade-tier",
        str(rust_repo),
        "--tier",
        "standard",
        "--allow-downgrade",
        "--reason",
        "Return to standard",
    )
    assert proc_rust_down.returncode == 0, proc_rust_down.stderr + proc_rust_down.stdout
    assert "cargo-llvm-cov" not in ci_file.read_text(encoding="utf-8")
    rust_gate_std = read_gate_json(rust_repo)
    assert rust_gate_std["tier"] == "standard"
    assert rust_gate_std["verify_sha256"] == hashlib.sha256(
        (rust_repo / "scripts" / "verify.py").read_bytes()
    ).hexdigest()


@pytest.mark.parametrize(
    "extra_args",
    [
        [],
        ["--allow-downgrade"],
        ["--allow-downgrade", "--reason", "   \t  "],
    ],
)
def test_downgrade_fails_without_flag_and_reason(
    tmp_path: Path, extra_args: list[str]
) -> None:
    """Verify tier downgrade fails loudly without flag and non-empty reason."""
    repo = tmp_path / "downgrade-fail"
    assert (
        run_init_cli("init", str(repo), "--stack", "python", "--tier", "full", "--no-git").returncode
        == 0
    )
    before_bytes = (repo / ".gate-tier.json").read_bytes()

    proc_down = run_init_cli("upgrade-tier", str(repo), "--tier", "basic", *extra_args)
    assert proc_down.returncode != 0
    assert (repo / ".gate-tier.json").read_bytes() == before_bytes


def test_explicit_downgrade_with_reason_succeeds(tmp_path: Path) -> None:
    """Verify explicit tier downgrade records reason in history."""
    repo = tmp_path / "downgrade-ok"
    assert (
        run_init_cli("init", str(repo), "--stack", "python", "--tier", "full", "--no-git").returncode
        == 0
    )

    proc_down = run_init_cli(
        "upgrade-tier",
        str(repo),
        "--tier",
        "basic",
        "--allow-downgrade",
        "--reason",
        "Temporary spike",
    )
    assert proc_down.returncode == 0, proc_down.stderr + proc_down.stdout

    gate = read_gate_json(repo)
    assert gate["tier"] == "basic"
    history = gate["history"]
    assert isinstance(history, list)
    last_entry = history[-1]
    assert last_entry["action"] == "downgrade"
    assert last_entry["from_tier"] == "full"
    assert last_entry["to_tier"] == "basic"
    assert last_entry["reason"] == "Temporary spike"


def test_upgrade_tier_missing_gate_file_fails(tmp_path: Path) -> None:
    """Verify upgrade-tier fails when .gate-tier.json does not exist."""
    proc = run_init_cli("upgrade-tier", str(tmp_path), "--tier", "standard")
    assert proc.returncode != 0


@pytest.mark.parametrize("broken_target", ["ci", "verify"])
def test_upgrade_tier_broken_anchor_fails_without_modifying_gate_file(
    tmp_path: Path, broken_target: str
) -> None:
    """Verify upgrade-tier fails cleanly when ci.yml or verify.py anchor is absent."""
    repo = tmp_path / f"broken-anchor-{broken_target}"
    assert (
        run_init_cli("init", str(repo), "--stack", "python", "--tier", "basic", "--no-git").returncode
        == 0
    )
    gate_file = repo / ".gate-tier.json"
    ci_file = repo / ".github" / "workflows" / "ci.yml"
    verify_file = repo / "scripts" / "verify.py"

    if broken_target == "ci":
        write_lf(
            ci_file,
            ci_file.read_text(encoding="utf-8").replace("  GATE_TIER: basic\n", ""),
        )
    else:
        write_lf(
            verify_file,
            verify_file.read_text(encoding="utf-8").replace('DEFAULT_TIER = "basic"\n', ""),
        )

    gate_before = gate_file.read_bytes()
    ci_before = ci_file.read_bytes()
    verify_before = verify_file.read_bytes()

    proc = run_init_cli("upgrade-tier", str(repo), "--tier", "standard")
    assert proc.returncode != 0
    assert gate_file.read_bytes() == gate_before
    assert ci_file.read_bytes() == ci_before
    assert verify_file.read_bytes() == verify_before


def test_verify_env_and_tamper_fail_closed(tmp_path: Path) -> None:
    """Verify GATE_TIER mismatch, CI tool-skip refusal, SHA tampering, and no-git pre-commit."""
    repo = tmp_path / "fail-closed"
    base_env = build_python_tool_env(strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", "python", "--tier", "standard", "--no-git", env=base_env
        ).returncode
        == 0
    )

    no_git_pc = run_verify_script(repo, "--pre-commit", env=base_env)
    assert no_git_pc.returncode != 0
    assert "requires a git work tree" in (no_git_pc.stdout + no_git_pc.stderr)

    env_stricter = dict(base_env)
    env_stricter["GATE_TIER"] = "full"
    proc_stricter = run_verify_script(repo, env=env_stricter)
    assert proc_stricter.returncode != 0
    assert "stricter" in (proc_stricter.stdout + proc_stricter.stderr)

    env_weaker = dict(base_env)
    env_weaker["GATE_TIER"] = "basic"
    proc_weaker = run_verify_script(repo, env=env_weaker)
    assert proc_weaker.returncode != 0
    assert "weaker" in (proc_weaker.stdout + proc_weaker.stderr)

    env_ci = dict(base_env)
    env_ci["CI"] = "true"
    proc_ci_skip = run_verify_script(repo, "--allow-missing-tools", env=env_ci)
    assert proc_ci_skip.returncode != 0
    assert "--allow-missing-tools is forbidden" in (proc_ci_skip.stdout + proc_ci_skip.stderr)

    gate_file = repo / ".gate-tier.json"
    orig_gate_bytes = gate_file.read_bytes()
    gate_no_sha = json.loads(orig_gate_bytes.decode("utf-8"))
    del gate_no_sha["verify_sha256"]
    write_lf(gate_file, json.dumps(gate_no_sha, indent=2) + "\n")
    proc_no_sha = run_verify_script(repo, env=base_env)
    assert proc_no_sha.returncode != 0
    assert "Missing verify_sha256" in (proc_no_sha.stdout + proc_no_sha.stderr)

    gate_file.write_bytes(orig_gate_bytes)
    verify_file = repo / "scripts" / "verify.py"
    write_lf(verify_file, verify_file.read_text(encoding="utf-8") + "# tampered\n")
    proc_tampered = run_verify_script(repo, env=base_env)
    assert proc_tampered.returncode != 0
    assert "SHA-256 mismatch" in (proc_tampered.stdout + proc_tampered.stderr)


def test_verify_env_file_handling(tmp_path: Path) -> None:
    """Verify gitignored .env passes full verify while staged/tracked .env fail."""
    repo = tmp_path / "env-handling"
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    assert (
        run_init_cli("init", str(repo), "--stack", "python", "--tier", "basic", env=env).returncode
        == 0
    )

    dummy_token = "ghp_" + "1234567890abcdefghij1234567890"
    write_lf(repo / ".env", f"TOKEN={dummy_token}\n")
    proc_ignored = run_verify_script(repo, env=env)
    assert proc_ignored.returncode == 0, proc_ignored.stdout + proc_ignored.stderr

    write_lf(repo / ".env.example", "TOKEN=changeme_placeholder\n")
    assert run_git(repo, "add", ".env.example", env=env).returncode == 0
    proc_example = run_verify_script(repo, "--pre-commit", env=env)
    assert proc_example.returncode == 0, proc_example.stdout + proc_example.stderr

    write_lf(repo / ".env.production", "APP_ENV=prod\n")
    assert run_git(repo, "add", "-f", ".env.production", env=env).returncode == 0
    proc_prod_staged = run_verify_script(repo, "--pre-commit", env=env)
    assert proc_prod_staged.returncode != 0
    assert "Staged .env file is forbidden" in proc_prod_staged.stdout
    assert run_git(repo, "rm", "-f", "--cached", ".env.production", env=env).returncode == 0

    assert run_git(repo, "add", "-f", ".env", env=env).returncode == 0
    proc_env_staged = run_verify_script(repo, "--pre-commit", env=env)
    assert proc_env_staged.returncode != 0
    assert "Staged .env file is forbidden" in proc_env_staged.stdout

    assert run_git(repo, "commit", "--no-verify", "-m", "force env", env=env).returncode == 0
    proc_env_tracked = run_verify_script(repo, env=env)
    assert proc_env_tracked.returncode != 0
    assert "Tracked or un-gitignored .env file is forbidden" in proc_env_tracked.stdout


@pytest.mark.parametrize(("rule_name", "secret_value"), DUMMY_SECRETS)
def test_verify_blocks_planted_secrets_without_echoing(
    shared_basic_secret_repo: Path,
    rule_name: str,
    secret_value: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify check_secrets and verify.py block all secret rules without echoing."""
    env = build_python_tool_env(strip_ci=True)
    verify_mod = load_verify_module(shared_basic_secret_repo)
    leak_path = shared_basic_secret_repo / "leak.txt"
    write_lf(leak_path, f"CONFIG={secret_value}\n")
    try:
        assert verify_mod.check_secrets(shared_basic_secret_repo, False, False) is False, rule_name
        captured = capsys.readouterr()
        assert secret_value not in (captured.out + captured.err)
        if rule_name in {
            "private-key-header",
            "aws-access-key",
            "placeholder-then-real",
            "middle-000-and-test",
        }:
            proc_verify = run_verify_script(shared_basic_secret_repo, env=env)
            combined = proc_verify.stdout + proc_verify.stderr
            assert proc_verify.returncode != 0, rule_name
            assert secret_value not in combined
    finally:
        leak_path.unlink(missing_ok=True)


def test_verify_secret_edge_encodings_and_self_scan(tmp_path: Path) -> None:
    """Verify UTF-16LE, >8192+NUL files, and scripts/verify.py itself are scanned."""
    repo = tmp_path / "secret-edges"
    env = build_python_tool_env(strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", "python", "--tier", "basic", "--no-git", env=env
        ).returncode
        == 0
    )

    secret = "ghp_" + "1234567890abcdefghij1234567890"
    utf16_path = repo / "utf16_secret.txt"
    utf16_path.write_bytes(f"TOKEN={secret}\n".encode("utf-16-le"))
    proc_utf16 = run_verify_script(repo, env=env)
    assert proc_utf16.returncode != 0
    assert secret not in (proc_utf16.stdout + proc_utf16.stderr)
    utf16_path.unlink()

    large_path = repo / "late_nul.txt"
    large_path.write_bytes((b"a" * 9000) + b"\x00\nTOKEN=" + secret.encode("utf-8") + b"\n")
    proc_large = run_verify_script(repo, env=env)
    assert proc_large.returncode != 0
    assert secret not in (proc_large.stdout + proc_large.stderr)
    large_path.unlink()

    verify_path = repo / "scripts" / "verify.py"
    write_lf(verify_path, verify_path.read_text(encoding="utf-8") + f"# TOKEN={secret}\n")
    update_gate_verify_sha(repo)
    proc_self = run_verify_script(repo, env=env)
    assert proc_self.returncode != 0
    assert "scripts/verify.py" in proc_self.stdout
    assert secret not in (proc_self.stdout + proc_self.stderr)


@pytest.mark.parametrize(
    "bad_snippet",
    [
        "      - name: Bypass\n        continue-on-error: true\n        run: echo x\n",
        '      - name: Bypass\n        continue-on-error: "true"\n        run: echo x\n',
        "      - name: Bypass\n        continue-on-error: 'true'\n        run: echo x\n",
        "      - name: Bypass\n        continue-on-error: ${{ true }}\n        run: echo x\n",
        "      - name: Bypass\n        run: echo x || true\n",
        "      - name: Bypass\n        run: echo x || exit 0\n",
        "      - name: Bypass\n        run: echo x || :\n",
        "      - name: Bypass\n        run: echo x; exit 0\n",
        "      - name: Bypass\n        run: jest --passWithNoTests\n",
        "      - name: Bypass\n        run: ruff check --exit-zero .\n",
        "      - name: Bypass\n        if: always()\n        run: echo x\n",
        "      - name: Bypass\n        if: ${{ failure() || always() }}\n        run: echo x\n",
        "      - name: Bypass\n        run: set +e; echo x\n",
        "      - name: Bypass\n        run: set +o errexit; echo x\n",
        "      - name: Bypass\n        run: pytest | tail -n 5\n",
        (
            "      - name: Guarded step 1\n"
            "        run: |\n"
            "          set -o pipefail\n"
            "          python scripts/verify.py | cat\n"
            "      - name: Unguarded step 2\n"
            "        run: pytest | tail -n 5\n"
        ),
    ],
)
def test_verify_blocks_ci_silent_exits(
    shared_basic_ci_repo: Path,
    bad_snippet: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify CI scan and verify.py reject workflows with bypasses or unguarded pipes."""
    env = build_python_tool_env(strip_ci=True)
    verify_mod = load_verify_module(shared_basic_ci_repo)
    ci_path = shared_basic_ci_repo / ".github" / "workflows" / "ci.yml"
    orig_ci = ci_path.read_text(encoding="utf-8")
    try:
        write_lf(ci_path, orig_ci + bad_snippet)
        assert verify_mod.check_ci_workflows(shared_basic_ci_repo, False, False) is False
        assert "CI bypass pattern" in capsys.readouterr().out
        if any(
            marker in bad_snippet
            for marker in (
                "continue-on-error: true",
                "|| true",
                "if: always()",
                "Unguarded step 2",
            )
        ):
            proc_verify = run_verify_script(shared_basic_ci_repo, env=env)
            assert proc_verify.returncode != 0
    finally:
        write_lf(ci_path, orig_ci)


def test_verify_ci_allows_pipefail_and_quoted_pipes_and_requires_workflow(tmp_path: Path) -> None:
    """Verify guarded CI pipes pass while missing or non-verify workflows fail."""
    repo = tmp_path / "ci-rules"
    env = build_python_tool_env(strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", "python", "--tier", "basic", "--no-git", env=env
        ).returncode
        == 0
    )

    ci_path = repo / ".github" / "workflows" / "ci.yml"
    orig_ci = ci_path.read_text(encoding="utf-8")
    good_steps = (
        "      - name: Guarded pipe\n"
        "        run: |\n"
        "          set -o pipefail\n"
        "          pytest | tail -n 5\n"
        "      - name: Quoted expression\n"
        '        run: pytest -k "foo|bar"\n'
    )
    write_lf(ci_path, orig_ci + good_steps)
    proc_good = run_verify_script(repo, env=env)
    assert proc_good.returncode == 0, proc_good.stdout + proc_good.stderr

    write_lf(
        ci_path,
        "name: Empty\non: [push]\njobs:\n  noop:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - run: echo ok\n",
    )
    proc_no_verify = run_verify_script(repo, env=env)
    assert proc_no_verify.returncode != 0
    assert "invokes scripts/verify.py" in proc_no_verify.stdout

    ci_path.unlink()
    proc_no_wf = run_verify_script(repo, env=env)
    assert proc_no_wf.returncode != 0
    assert "No CI workflow files found" in proc_no_wf.stdout


@pytest.mark.parametrize(
    ("stack", "rel_path", "bad_markers", "comment_line"),
    [
        (
            "python",
            "tests/test_skip_cases.py",
            [
                '@pytest.mark.skip(reason="x")\ndef test_s() -> None:\n    assert 1 == 1\n',
                '@pytest.mark.skipif(True, reason="x")\ndef test_s() -> None:\n    assert 1 == 1\n',
                '@pytest.mark.xfail(reason="x")\ndef test_s() -> None:\n    assert 1 == 1\n',
                'import pytest\ndef test_s() -> None:\n    pytest.skip("x")\n',
                'import unittest\n@unittest.skip("x")\ndef test_s() -> None:\n    assert 1 == 1\n',
                "import unittest\n@unittest.expectedFailure\ndef test_s() -> None:\n    assert 1 == 1\n",
                'import unittest\ndef test_s() -> None:\n    raise unittest.SkipTest("x")\n',
            ],
            "# @pytest.mark.skip(reason='commented out')\n",
        ),
        (
            "ts",
            "tests/skip.test.mjs",
            [
                'test("x", (t) => { t.skip("reason"); });\n',
                'test("x", { skip: true }, () => {});\n',
                'test("x", { todo: true }, () => {});\n',
                'test.only("x", () => {});\n',
                'it.skip("x", () => {});\n',
                'test.skip("x", () => {});\n',
                'describe.skip("x", () => {});\n',
                'xit("x", () => {});\n',
                'xtest("x", () => {});\n',
                'test.todo("x");\n',
                'test("x", (t) => { t.todo("reason"); });\n',
            ],
            '// test.skip("commented out", () => {});\n',
        ),
        (
            "rust",
            "src/skip_cases.rs",
            [
                "#[ignore]\nfn skipped() {}\n",
                '#[cfg_attr(feature = "x", ignore)]\nfn skipped() {}\n',
            ],
            "// #[ignore]\n",
        ),
    ],
)
def test_verify_skip_test_markers_all_stacks_both_modes(
    tmp_path: Path,
    stack: str,
    rel_path: str,
    bad_markers: list[str],
    comment_line: str,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Verify skip-test markers fail and comment-only markers pass in both modes."""
    repo = tmp_path / f"skip-{stack}"
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", stack, "--tier", "basic", "--no-commit", env=env
        ).returncode
        == 0
    )
    assert run_git(repo, "add", "-A", env=env).returncode == 0
    assert run_git(repo, "commit", "--no-verify", "-m", "commit 0", env=env).returncode == 0

    verify_mod = load_verify_module(repo)
    target = repo / rel_path
    git_bin = shutil.which("git")
    assert git_bin is not None
    git_dir = str(Path(git_bin).parent)
    restricted_env = dict(env)
    if stack != "python":
        restricted_env["PATH"] = f"{Path(sys.executable).parent}{os.pathsep}{git_dir}"
    allow_args = ["--allow-missing-tools"] if stack != "python" else []

    for idx, marker_code in enumerate(bad_markers):
        write_lf(target, marker_code)
        assert run_git(repo, "add", rel_path, env=env).returncode == 0
        assert verify_mod.check_skipped_tests(repo, stack, True, True) is False, marker_code
        assert "Skipped test marker" in capsys.readouterr().out
        assert verify_mod.check_skipped_tests(repo, stack, False, True) is False, marker_code
        assert "Skipped test marker" in capsys.readouterr().out
        if idx == 0:
            proc_pc = run_verify_script(repo, "--pre-commit", *allow_args, env=restricted_env)
            assert proc_pc.returncode != 0
            assert "Skipped test marker" in proc_pc.stdout
            proc_full = run_verify_script(repo, *allow_args, env=restricted_env)
            assert proc_full.returncode != 0
            assert "Skipped test marker" in proc_full.stdout

    write_lf(target, comment_line)
    assert run_git(repo, "add", rel_path, env=env).returncode == 0
    assert verify_mod.check_skipped_tests(repo, stack, True, True) is True
    assert "PASS: skip-test scan" in capsys.readouterr().out
    assert verify_mod.check_skipped_tests(repo, stack, False, True) is True
    assert "PASS: skip-test scan" in capsys.readouterr().out
    proc_ok_pc = run_verify_script(repo, "--pre-commit", *allow_args, env=restricted_env)
    assert proc_ok_pc.returncode == 0, proc_ok_pc.stdout + proc_ok_pc.stderr
    proc_ok_full = run_verify_script(repo, *allow_args, env=restricted_env)
    assert proc_ok_full.returncode == 0, proc_ok_full.stdout + proc_ok_full.stderr


@pytest.mark.parametrize("tier", ["standard", "full"])
def test_verify_python_behavioral_guards(tmp_path: Path, tier: str) -> None:
    """Verify AST test quality, suppression justify, suppress(), and import smoke."""
    repo = tmp_path / f"py-guards-{tier}"
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", "python", "--tier", tier, "--no-commit", env=env
        ).returncode
        == 0
    )
    assert run_git(repo, "add", "-A", env=env).returncode == 0
    assert run_git(repo, "commit", "--no-verify", "-m", "commit 0", env=env).returncode == 0
    pkg = f"py_guards_{tier}".replace("-", "_")
    init_py = repo / "src" / pkg / "__init__.py"
    smoke_py = repo / "tests" / "test_smoke.py"
    orig_init = init_py.read_text(encoding="utf-8")
    orig_smoke = smoke_py.read_text(encoding="utf-8")

    # Test AST test quality checks via generated module + --pre-commit verify.py.
    verify_mod = load_verify_module(repo)
    assert not verify_mod.check_python_ast_tests(
        {"tests/test_bad.py": "def test_empty() -> None:\n    pass\n"}
    )
    assert not verify_mod.check_python_ast_tests(
        {"tests/test_bad.py": "def test_taut() -> None:\n    assert True\n"}
    )
    assert not verify_mod.check_python_ast_tests(
        {
            "tests/test_bad.py": (
                "def test_outer() -> None:\n"
                "    def inner(x: int) -> None:\n"
                "        assert x == 1\n"
            )
        }
    )

    write_lf(
        smoke_py,
        orig_smoke + "\ndef test_tautology() -> None:\n    assert True\n",
    )
    assert run_git(repo, "add", "tests/test_smoke.py", env=env).returncode == 0
    proc_ast = run_verify_script(repo, "--pre-commit", env=env)
    assert proc_ast.returncode != 0
    assert "tautological assert" in proc_ast.stdout
    write_lf(smoke_py, orig_smoke)
    assert run_git(repo, "add", "tests/test_smoke.py", env=env).returncode == 0

    # Test suppression guard across all banned markers vs justified comment.
    for bare_comment in (
        "# noqa: E722",
        "# ruff: noqa",
        "# flake8: noqa",
        "# pylint: disable=all",
        "# type: ignore",
        "# pragma: no cover",
    ):
        assert not verify_mod.check_python_suppressions({"src/mod.py": f"x = 1  {bare_comment}\n"})
    assert verify_mod.check_python_suppressions(
        {"src/mod.py": "x = 1  # noqa: E722  # justify: vendor api\n"}
    )

    write_lf(init_py, orig_init + "\nVALUE = 1  # noqa: E722\n")
    assert run_git(repo, "add", f"src/{pkg}/__init__.py", env=env).returncode == 0
    proc_supp = run_verify_script(repo, "--pre-commit", env=env)
    assert proc_supp.returncode != 0
    assert "suppression comment missing '# justify:" in proc_supp.stdout
    write_lf(init_py, orig_init)
    assert run_git(repo, "add", f"src/{pkg}/__init__.py", env=env).returncode == 0

    # Test contextlib.suppress(Exception / BaseException) in src/.
    assert not verify_mod.check_python_suppress_calls(
        {
            f"src/{pkg}/mod.py": (
                "import contextlib\n"
                "def f() -> None:\n"
                "    with contextlib.suppress(Exception):\n"
                "        pass\n"
            )
        }
    )
    assert not verify_mod.check_python_suppress_calls(
        {
            f"src/{pkg}/mod.py": (
                "from contextlib import suppress as s\n"
                "def f() -> None:\n"
                "    with s(BaseException):\n"
                "        pass\n"
            )
        }
    )

    write_lf(
        init_py,
        orig_init
        + "\nfrom contextlib import suppress as s\n\n\n"
        + "def ignore_err() -> None:\n"
        + "    with s(BaseException):\n"
        + "        pass\n",
    )
    assert run_git(repo, "add", f"src/{pkg}/__init__.py", env=env).returncode == 0
    proc_ctx = run_verify_script(repo, "--pre-commit", env=env)
    assert proc_ctx.returncode != 0
    assert "broad suppress(Exception/BaseException) is forbidden" in proc_ctx.stdout
    write_lf(init_py, orig_init)
    assert run_git(repo, "add", f"src/{pkg}/__init__.py", env=env).returncode == 0

    # Test import-all smoke check catches import-time exception in full verify.py.
    bomb_path = repo / "src" / pkg / "import_bomb.py"
    write_lf(bomb_path, 'raise RuntimeError("boom")\n')
    proc_bomb = run_verify_script(repo, env=env)
    assert proc_bomb.returncode != 0
    assert "import smoke failed" in proc_bomb.stdout


def test_verify_standard_rejects_zero_tests(tmp_path: Path) -> None:
    """Verify standard tier fails when zero tests exist in Python repo."""
    repo = tmp_path / "zero-tests"
    env = build_python_tool_env(strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", "python", "--tier", "standard", "--no-git", env=env
        ).returncode
        == 0
    )
    (repo / "tests" / "test_smoke.py").unlink()
    proc_verify = run_verify_script(repo, env=env)
    assert proc_verify.returncode != 0


def test_node_zero_test_regex_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify node --test rejects zero, empty, and spoofed outputs."""
    repo = tmp_path / "node-zero-tests"
    assert (
        run_init_cli("init", str(repo), "--stack", "ts", "--tier", "standard", "--no-git").returncode
        == 0
    )
    verify_mod = load_verify_module(repo)

    for stdout_text, expected in (
        ("\u2139 tests 0\n\u2139 pass 0\n", False),
        ("# tests 0\n", False),
        ("", False),
        ("tests 5\n\u2139 tests 0\n", False),
        ("\u2139 tests 1\n\u2139 pass 1\n", True),
    ):
        fake_proc = subprocess.CompletedProcess(
            args=["node", "--test"],
            returncode=0,
            stdout=stdout_text,
            stderr="",
        )
        monkeypatch.setattr(
            verify_mod.subprocess,
            "run",
            lambda *args, proc=fake_proc, **kwargs: proc,
        )
        assert verify_mod.run_node_test_step("node", repo, None) is expected


def test_verify_ts_missing_tools_fails_unless_allowed(tmp_path: Path) -> None:
    """Verify verify.py fails on absent TS tools unless --allow-missing-tools."""
    repo = tmp_path / "ts-missing-tools"
    assert (
        run_init_cli("init", str(repo), "--stack", "ts", "--tier", "standard", "--no-git").returncode
        == 0
    )

    restricted_env = os.environ.copy()
    restricted_env.pop("CI", None)
    restricted_env["PATH"] = str(Path(sys.executable).parent)

    proc_fail = run_verify_script(repo, env=restricted_env)
    assert proc_fail.returncode != 0

    proc_allow = run_verify_script(repo, "--allow-missing-tools", env=restricted_env)
    assert proc_allow.returncode == 0, proc_allow.stderr + proc_allow.stdout


def test_verify_root_and_diff_check(tmp_path: Path) -> None:
    """Verify --root works from outside repo and --diff-check catches weakening."""
    repo = tmp_path / "diff-py"
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    assert (
        run_init_cli("init", str(repo), "--stack", "python", "--tier", "full", env=env).returncode == 0
    )

    outside_root = run_verify_script(repo, "--root", str(repo), cwd=tmp_path, env=env)
    assert outside_root.returncode == 0, outside_root.stdout + outside_root.stderr

    clean_diff = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert clean_diff.returncode == 0, clean_diff.stdout + clean_diff.stderr

    verify_path = repo / "scripts" / "verify.py"
    orig_verify = verify_path.read_text(encoding="utf-8")
    write_lf(verify_path, orig_verify + "# edited\n")
    diff_verify = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_verify.returncode != 0
    assert "scripts/verify.py was modified" in diff_verify.stdout
    write_lf(verify_path, orig_verify)

    gate_path = repo / ".gate-tier.json"
    orig_gate = gate_path.read_text(encoding="utf-8")
    lowered_floor = json.loads(orig_gate)
    lowered_floor["coverage_floor"] = 50
    write_lf(gate_path, json.dumps(lowered_floor, indent=2) + "\n")
    diff_floor = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_floor.returncode != 0
    assert "lowered coverage_floor" in diff_floor.stdout

    removed_sha = json.loads(orig_gate)
    del removed_sha["verify_sha256"]
    write_lf(gate_path, json.dumps(removed_sha, indent=2) + "\n")
    diff_sha = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_sha.returncode != 0
    assert "removed verify_sha256" in diff_sha.stdout
    write_lf(gate_path, orig_gate)

    evil_wf = repo / ".github" / "workflows" / "evil.yml"
    write_lf(
        evil_wf,
        "name: Evil\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n"
        "    steps:\n      - continue-on-error: true\n        run: echo bad\n",
    )
    diff_evil = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_evil.returncode != 0
    assert "continue-on-error" in diff_evil.stdout
    evil_wf.unlink()

    pyproject_path = repo / "pyproject.toml"
    orig_pyproject = pyproject_path.read_text(encoding="utf-8")

    multiline_pfi = orig_pyproject.replace(
        '"scripts/verify.py" = ["S404", "S603"]\n',
        '"scripts/verify.py" = ["S404", "S603"]\n"src/*.py" = [\n  "S101",\n]\n',
    )
    write_lf(pyproject_path, multiline_pfi)
    diff_pfi = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_pfi.returncode != 0
    assert "per-file-ignores" in diff_pfi.stdout

    added_ruff_ignore = orig_pyproject.replace(
        'select = ["E722", "F", "B", "UP", "SIM", "BLE", "S", "I"]\n',
        'select = ["E722", "F", "B", "UP", "SIM", "BLE", "S", "I"]\nignore = ["E501"]\n',
    )
    write_lf(pyproject_path, added_ruff_ignore)
    diff_ruff = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_ruff.returncode != 0
    assert "ignore rules" in diff_ruff.stdout

    added_mypy_untyped = orig_pyproject.replace(
        "strict = true\n",
        "strict = true\ndisallow_untyped_defs = false\n",
    )
    write_lf(pyproject_path, added_mypy_untyped)
    diff_mypy = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_mypy.returncode != 0
    assert "disallow_untyped_defs = false outside tests.*" in diff_mypy.stdout
    write_lf(pyproject_path, orig_pyproject)

    ts_repo = tmp_path / "diff-ts"
    assert (
        run_init_cli(
            "init", str(ts_repo), "--stack", "ts", "--tier", "standard", "--no-commit", env=env
        ).returncode
        == 0
    )
    assert run_git(ts_repo, "add", "-A", env=env).returncode == 0
    assert (
        run_git(ts_repo, "commit", "--no-verify", "-m", "commit 0", env=env).returncode == 0
    )
    tsconfig_path = ts_repo / "tsconfig.json"
    tsconfig_data = json.loads(tsconfig_path.read_text(encoding="utf-8"))
    del tsconfig_data["compilerOptions"]["strict"]
    write_lf(tsconfig_path, json.dumps(tsconfig_data, indent=2) + "\n")
    diff_ts = run_verify_script(ts_repo, "--diff-check", "HEAD", env=env)
    assert diff_ts.returncode != 0
    assert "compilerOptions.strict" in diff_ts.stdout


def test_verify_aggregated_reporting_and_counts(tmp_path: Path) -> None:
    """Verify verify.py aggregates all failed checks and includes counts on PASS lines."""
    repo = tmp_path / "summary-repo"
    env = build_python_tool_env(strip_ci=True)
    assert (
        run_init_cli(
            "init", str(repo), "--stack", "python", "--tier", "standard", "--no-git", env=env
        ).returncode
        == 0
    )

    proc_ok = run_verify_script(repo, env=env)
    assert proc_ok.returncode == 0, proc_ok.stdout + proc_ok.stderr
    assert "PASS: secret scan (" in proc_ok.stdout
    assert "PASS: CI workflow scan (1 workflow files)" in proc_ok.stdout
    assert "PASS: skip-test scan (" in proc_ok.stdout
    assert "PASS: AST test quality (1 tests in 1 files)" in proc_ok.stdout
    assert "PASS: suppression guard (" in proc_ok.stdout
    assert "PASS: exception-suppress guard (" in proc_ok.stdout
    assert "PASS: import smoke (1 modules)" in proc_ok.stdout
    assert "SUMMARY: 0 failed," in proc_ok.stdout

    write_lf(repo / "leak.txt", "TOKEN=" + ("ghp_" + "1234567890abcdefghij1234567890") + "\n")
    ci_path = repo / ".github" / "workflows" / "ci.yml"
    write_lf(
        ci_path,
        ci_path.read_text(encoding="utf-8") + "      - name: Bad\n        run: echo x || true\n",
    )
    write_lf(
        repo / "tests" / "test_skip.py",
        '@pytest.mark.skip(reason="x")\ndef test_s() -> None:\n    assert 1 == 2\n',
    )
    proc_fail = run_verify_script(repo, env=env)
    assert proc_fail.returncode != 0
    assert "SUMMARY: " in proc_fail.stdout
    assert "FAILED CHECKS:" in proc_fail.stdout
    failed_line = [
        line for line in proc_fail.stdout.splitlines() if line.startswith("FAILED CHECKS:")
    ][0]
    for check_name in ("secret scan", "CI workflow scan", "skip-test scan"):
        assert check_name in failed_line


def test_real_git_pre_commit_red_to_green_and_full_tier(tmp_path: Path) -> None:
    """Verify real git pre-commit hook blocks bad commits and passes clean ones."""
    repo = tmp_path / "e2e-repo"
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)

    # Step 1: Initialize python repo at standard tier with Commit 0 and real git hook.
    proc_init = run_init_cli("init", str(repo), "--stack", "python", "--tier", "standard", env=env)
    assert proc_init.returncode == 0, proc_init.stderr + proc_init.stdout

    # Step 2: Plant dummy AWS secret and confirm pre-commit hook blocks commit without echoing.
    dummy_aws = "AKIA" + "IOSFODNN7EXAMPLE"
    secret_file = repo / "secret_leak.txt"
    write_lf(secret_file, f"KEY={dummy_aws}\n")
    assert run_git(repo, "add", "secret_leak.txt", env=env).returncode == 0
    commit_secret = run_git(repo, "commit", "-m", "secret", env=env)
    assert commit_secret.returncode != 0
    assert dummy_aws not in (commit_secret.stdout + commit_secret.stderr)

    # Step 3: Remove secret, plant bad src/ code, verify RED in both verify.py and commit.
    assert run_git(repo, "rm", "--cached", "secret_leak.txt", env=env).returncode == 0
    secret_file.unlink()
    mod_py = repo / "src" / "e2e_repo" / "math_ops.py"
    write_lf(
        mod_py,
        "from contextlib import suppress\n\n\n"
        "def bad() -> None:\n"
        "    with suppress(Exception):\n"
        "        pass\n",
    )
    assert run_git(repo, "add", "src/e2e_repo/math_ops.py", env=env).returncode == 0
    assert run_verify_script(repo, env=env).returncode != 0
    assert run_git(repo, "commit", "-m", "broken", env=env).returncode != 0

    # Step 4: Replace with clean typed code and passing test, verify GREEN.
    write_lf(mod_py, "def add(a: int, b: int) -> int:\n    return a + b\n")
    smoke_test = repo / "tests" / "test_smoke.py"
    write_lf(
        smoke_test,
        "from e2e_repo import health\n"
        "from e2e_repo.math_ops import add\n\n\n"
        "def test_add() -> None:\n"
        '    assert health() == "ok"\n'
        "    assert add(2, 3) == 5\n",
    )
    assert run_git(repo, "add", "src/e2e_repo/math_ops.py", "tests/test_smoke.py", env=env).returncode == 0
    verify_clean = run_verify_script(repo, env=env)
    assert verify_clean.returncode == 0, verify_clean.stdout + verify_clean.stderr
    commit_clean = run_git(repo, "commit", "-m", "clean", env=env)
    assert commit_clean.returncode == 0, commit_clean.stdout + commit_clean.stderr

    # Step 5: Upgrade to full tier, confirm pass, then verify skip check and downgrade block.
    acceptance_before = (repo / "ACCEPTANCE.md").read_text(encoding="utf-8")
    proc_full = run_init_cli("upgrade-tier", str(repo), "--tier", "full", env=env)
    assert proc_full.returncode == 0, proc_full.stderr + proc_full.stdout

    gate = read_gate_json(repo)
    assert gate["tier"] == "full"
    history = gate["history"]
    assert isinstance(history, list) and len(history) == 2
    assert (repo / "ACCEPTANCE.md").read_text(encoding="utf-8") == acceptance_before

    verify_full = run_verify_script(repo, env=env)
    assert verify_full.returncode == 0, verify_full.stdout + verify_full.stderr

    write_lf(
        smoke_test,
        "import pytest\n\nfrom e2e_repo.math_ops import add\n\n\n"
        "def test_add() -> None:\n    assert add(2, 3) == 5\n\n\n"
        '@pytest.mark.skip(reason="demo")\n'
        "def test_skipped() -> None:\n    assert True\n",
    )
    verify_skip = run_verify_script(repo, env=env)
    assert verify_skip.returncode != 0
    assert "Skipped test marker" in verify_skip.stdout

    silent_downgrade = run_init_cli("upgrade-tier", str(repo), "--tier", "basic", env=env)
    assert silent_downgrade.returncode != 0


def test_ci_yml_runs_pr_diff_check_without_run_expression_injection(tmp_path: Path) -> None:
    """Verify CI runs --diff-check on PRs via env BASE_REF with zero ${{ }} in run."""
    for stack in ("python", "ts", "rust"):
        repo = tmp_path / f"ci_{stack}"
        proc = run_init_cli("init", str(repo), "--stack", stack, "--tier", "full", "--no-git")
        assert proc.returncode == 0, proc.stderr + proc.stdout
        ci_text = (repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "fetch-depth: 0" in ci_text
        assert "if: github.event_name == 'pull_request'" in ci_text
        assert "BASE_REF: ${{ github.base_ref }}" in ci_text
        assert '--diff-check "origin/${BASE_REF}"' in ci_text
        for line in ci_text.splitlines():
            if line.strip().startswith("run:"):
                assert "${{" not in line, f"Expression injection in run line: {line}"


def test_ui_preset_generates_dtcg_m3_tokens_and_catches_planted_defects(tmp_path: Path) -> None:
    """Verify --ui enforces W3C DTCG v2025.10 tokens, WCAG 2.2 contrast, and CSS hygiene."""
    repo = tmp_path / "ui_app"
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)

    proc = run_init_cli("init", str(repo), "--stack", "python", "--tier", "basic", "--ui", env=env)
    assert proc.returncode == 0, proc.stderr + proc.stdout

    gate = read_gate_json(repo)
    assert gate["ui"] is True
    assert gate["design_system"] == "m3-dtcg"
    assert (repo / "design" / "tokens.json").is_file()
    assert (repo / "design" / "tokens.css").is_file()
    acceptance_text = (repo / "ACCEPTANCE.md").read_text(encoding="utf-8")
    assert "## UX & UI design gates" in acceptance_text
    assert "IDOR/BOLA" in acceptance_text
    assert "BFLA" in acceptance_text
    assert "unbreakable invariants" in acceptance_text
    assert "different model family" in acceptance_text

    # Clean scaffold plus semantic CSS (including ID selector and url(#grad)) passes.
    write_lf(
        repo / "src" / "app.css",
        "#app {\n"
        "  color: var(--md-sys-color-on-surface);\n"
        "  background: var(--md-sys-color-surface);\n"
        "  clip-path: url(#hero-mask);\n"
        "}\n",
    )
    ok_clean = run_verify_script(repo, env=env)
    assert ok_clean.returncode == 0, ok_clean.stdout + ok_clean.stderr
    assert "PASS: design-tokens" in ok_clean.stdout

    # Planted defect 1: hardcoded hex color outside design/tokens.css fails loudly.
    write_lf(repo / "src" / "app.css", ".card { color: #ff00aa; }\n")
    fail_hex = run_verify_script(repo, env=env)
    assert fail_hex.returncode != 0
    assert "hardcoded color literal" in fail_hex.stdout

    # Planted defect 1b: universal selector bypass (* { outline: none; color: #f0f; }) fails loudly.
    write_lf(repo / "src" / "app.css", "* { outline: none; color: #ff00ff; }\n")
    fail_star = run_verify_script(repo, env=env)
    assert fail_star.returncode != 0
    assert "outline: none/0" in fail_star.stdout
    assert "hardcoded color literal" in fail_star.stdout

    # Planted defect 1c: multiline color + empty allow reason + outline-width: 0 all fail loudly.
    write_lf(
        repo / "src" / "app.css",
        ".a {\n  color:\n    #ff00aa;\n}\n"
        ".b { outline-width: 0; /* design-token-allow: not-for-outline */ }\n",
    )
    fail_multi = run_verify_script(repo, env=env)
    assert fail_multi.returncode != 0
    assert "outline: none/0" in fail_multi.stdout

    # Planted defect 2: bare outline: none fails loudly.
    write_lf(repo / "src" / "app.css", "button:focus { outline: none; }\n")
    fail_outline = run_verify_script(repo, env=env)
    assert fail_outline.returncode != 0
    assert "outline: none/0" in fail_outline.stdout

    # Restore clean CSS; Planted defect 3: low WCAG contrast in DTCG v2025.10 components fails loudly.
    write_lf(repo / "src" / "app.css", "#app { color: var(--md-sys-color-on-surface); }\n")
    tokens_path = repo / "design" / "tokens.json"
    orig_tokens = tokens_path.read_text(encoding="utf-8")
    tokens_obj = json.loads(orig_tokens)
    assert tokens_obj["ref"]["palette"]["white"]["$value"]["colorSpace"] == "srgb"
    tokens_obj["ref"]["palette"]["white"]["$value"]["components"] = [0.23, 0.43, 0.76]
    tokens_obj["ref"]["palette"]["white"]["$value"]["hex"] = "#3b6ec2"
    write_lf(tokens_path, json.dumps(tokens_obj, indent=2) + "\n")
    fail_contrast = run_verify_script(repo, env=env)
    assert fail_contrast.returncode != 0
    assert "WCAG contrast fail" in fail_contrast.stdout

    # Planted defect 3b: zero contrast pairs checked fails closed (never silent PASS).
    write_lf(tokens_path, json.dumps({"custom": {"gap": {"$type": "dimension", "$value": {"value": 4, "unit": "px"}}}}) + "\n")
    fail_zero = run_verify_script(repo, env=env)
    assert fail_zero.returncode != 0
    assert "checked 0 token pairs" in fail_zero.stdout

    # Planted defect 4: dangling DTCG alias fails loudly.
    broken_alias = orig_tokens.replace('"{ref.palette.primary-40}"', '"{ref.palette.missing}"', 1)
    write_lf(tokens_path, broken_alias)
    fail_alias = run_verify_script(repo, env=env)
    assert fail_alias.returncode != 0
    assert "unresolved token alias" in fail_alias.stdout

    # Restore tokens and confirm --diff-check blocks disabling ui gate and shadow override configs.
    write_lf(tokens_path, orig_tokens)
    write_lf(repo / "ruff.toml", 'ignore = ["S"]\n')
    shadow_fail = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert shadow_fail.returncode != 0
    assert "unmanaged override config ruff.toml" in shadow_fail.stdout
    (repo / "ruff.toml").unlink()

    gate["ui"] = False
    write_lf(repo / ".gate-tier.json", json.dumps(gate, indent=2) + "\n")
    diff_fail = run_verify_script(repo, "--diff-check", "HEAD", env=env)
    assert diff_fail.returncode != 0
    assert "disabled ui design gate" in diff_fail.stdout

    # Confirm PR CI fetches base-branch verify.py for --diff-check (anti self-policing).
    ci_text = (repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert 'git show "origin/${BASE_REF}:scripts/verify.py"' in ci_text


def test_ts_rust_safety_guards_and_upgrade_enable_ui(tmp_path: Path) -> None:
    """Verify TS/Rust suppression and TLS-disable guards plus upgrade-tier --enable-ui."""
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)

    # 1. upgrade-tier --enable-ui adds DTCG/M3 UI tokens to an existing backend repo.
    py_repo = tmp_path / "backend_to_ui"
    assert run_init_cli("init", str(py_repo), "--stack", "python", "--tier", "basic", env=env).returncode == 0
    assert "ui" not in read_gate_json(py_repo)
    up = run_init_cli(
        "upgrade-tier", str(py_repo), "--tier", "standard", "--enable-ui", env=env
    )
    assert up.returncode == 0, up.stderr + up.stdout
    gate = read_gate_json(py_repo)
    assert gate["ui"] is True
    assert gate["design_system"] == "m3-dtcg"
    assert (py_repo / "design" / "tokens.json").is_file()
    assert (py_repo / "design" / "tokens.css").is_file()
    assert "/design/tokens.json @owners" in (py_repo / ".github" / "CODEOWNERS").read_text(encoding="utf-8")
    v_py = run_verify_script(py_repo, env=env)
    assert v_py.returncode == 0, v_py.stdout + v_py.stderr

    # 2. TS safety guard blocks unjustified @ts-ignore and rejectUnauthorized: false.
    ts_repo = tmp_path / "ts_safety"
    assert run_init_cli("init", str(ts_repo), "--stack", "ts", "--tier", "standard", "--no-git", env=env).returncode == 0
    write_lf(
        ts_repo / "src" / "unsafe.mjs",
        "// @ts-ignore\nexport const opts = { rejectUnauthorized: false };\n",
    )
    v_ts_bad = run_verify_script(ts_repo, "--allow-missing-tools", env=env)
    assert v_ts_bad.returncode != 0
    assert "TLS verification disabled" in v_ts_bad.stdout
    assert "suppression missing 'justify: <reason>'" in v_ts_bad.stdout

    write_lf(
        ts_repo / "src" / "unsafe.mjs",
        "// @ts-ignore justify: third-party untyped export\nexport const opts = { rejectUnauthorized: true };\n",
    )
    v_ts_ok = run_verify_script(ts_repo, "--allow-missing-tools", env=env)
    assert "PASS: safety-guard" in v_ts_ok.stdout

    # 3. Rust safety guard blocks unjustified #[allow(...)] and danger_accept_invalid_certs(true).
    rs_repo = tmp_path / "rs_safety"
    assert run_init_cli("init", str(rs_repo), "--stack", "rust", "--tier", "standard", "--no-git", env=env).returncode == 0
    write_lf(
        rs_repo / "src" / "lib.rs",
        "#[allow(dead_code)]\npub fn bad() { let _ = danger_accept_invalid_certs(true); }\n",
    )
    v_rs_bad = run_verify_script(rs_repo, "--allow-missing-tools", env=env)
    assert v_rs_bad.returncode != 0
    assert "TLS verification disabled" in v_rs_bad.stdout
    assert "suppression missing 'justify: <reason>'" in v_rs_bad.stdout


def test_adopt_existing_repo_non_destructive_and_upgradeable(tmp_path: Path) -> None:
    """Verify adopt auto-detects stack, preserves existing code/CI/AGENTS, and upgrades."""
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    repo = tmp_path / "legacy_app"
    repo.mkdir()
    write_lf(repo / "requirements.txt", "requests==2.32.3\n")
    write_lf(repo / "app.py", '"""Legacy entry."""\n\n\ndef greet(name: str) -> str:\n    return f"hi {name}"\n')
    write_lf(repo / "AGENTS.md", "# Existing Rules\n\nKeep the legacy billing module frozen.\n")
    write_lf(repo / ".gitignore", "*.pyc\n")
    write_lf(
        repo / ".github" / "workflows" / "ci.yml",
        "name: Legacy CI\non: [push]\njobs:\n  test:\n    runs-on: ubuntu-latest\n    steps:\n      - run: echo ok\n",
    )

    res = run_init_cli("adopt", str(repo), "--isolated", "--no-git", env=env)
    assert res.returncode == 0, res.stdout + res.stderr
    assert "WARN: Existing .gitignore does not ignore .env" in res.stdout
    assert "quality-gates.yml" in res.stdout

    # Starter stubs must NOT be created in an existing repo; legacy ci.yml stays untouched.
    assert not (repo / "pyproject.toml").exists()
    assert not (repo / "src").exists()
    assert not (repo / "tests" / "test_smoke.py").exists()
    assert "Legacy CI" in (repo / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    assert (repo / ".github" / "workflows" / "quality-gates.yml").is_file()

    # Managed gate files and private marker are created cleanly.
    gate = read_gate_json(repo)
    assert gate["stack"] == "python"
    assert gate["tier"] == "basic"
    assert gate["isolated"] is True
    assert gate["ci_workflow"] == ".github/workflows/quality-gates.yml"
    assert (repo / "scripts" / "verify.py").is_file()
    assert (repo / ".private-project").is_file()
    assert (repo / "ACCEPTANCE.md").is_file()

    # Existing AGENTS.md rules are preserved alongside the fenced gate block.
    agents_text = (repo / "AGENTS.md").read_text(encoding="utf-8")
    assert "Keep the legacy billing module frozen." in agents_text
    assert "<!-- quality-gates:adopt:begin -->" in agents_text
    assert "blind architecture and adversarial red-team review" in agents_text

    # Existing code and verify script pass at adopted basic tier.
    v_basic = run_verify_script(repo, "--allow-missing-tools", env=env)
    assert v_basic.returncode == 0, v_basic.stdout + v_basic.stderr

    # Re-running adopt without --force refuses safely and points to upgrade-tier.
    res_again = run_init_cli("adopt", str(repo), "--no-git", env=env)
    assert res_again.returncode != 0
    assert "upgrade-tier" in res_again.stdout

    # adopt --force updates managed files WITHOUT wiping existing AGENTS.md rules.
    res_force = run_init_cli("adopt", str(repo), "--force", "--no-git", env=env)
    assert res_force.returncode == 0, res_force.stdout + res_force.stderr
    assert "Keep the legacy billing module frozen." in (repo / "AGENTS.md").read_text(encoding="utf-8")

    # upgrade-tier works seamlessly on an adopted repo with companion quality-gates.yml.
    up = run_init_cli("upgrade-tier", str(repo), "--tier", "standard", env=env)
    assert up.returncode == 0, up.stdout + up.stderr
    assert read_gate_json(repo)["tier"] == "standard"


def test_adopt_refuses_foreign_verify_py_without_force(tmp_path: Path) -> None:
    """Verify adopt does not silently hash an unrelated pre-existing scripts/verify.py."""
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    repo = tmp_path / "foreign_verify"
    repo.mkdir()
    write_lf(repo / "requirements.txt", "pytest\n")
    write_lf(repo / "scripts" / "verify.py", "print('unrelated custom script')\n")

    fail_res = run_init_cli("adopt", str(repo), "--no-git", env=env)
    assert fail_res.returncode != 0
    assert "verify.py already exists" in fail_res.stdout
    assert not (repo / ".gate-tier.json").exists()


def test_adopt_rejects_ambiguous_hybrid_stack_without_explicit_flag(tmp_path: Path) -> None:
    """Verify adopt refuses to guess when multiple stack manifests exist."""
    env = build_python_tool_env(with_git_identity=True, strip_ci=True)
    hybrid = tmp_path / "hybrid_repo"
    hybrid.mkdir()
    write_lf(hybrid / "package.json", '{"name": "hybrid"}\n')
    write_lf(hybrid / "Cargo.toml", '[package]\nname = "hybrid"\nversion = "0.1.0"\n')

    fail_res = run_init_cli("adopt", str(hybrid), "--no-git", env=env)
    assert fail_res.returncode != 0
    assert "Multiple stacks detected" in fail_res.stdout

    ok_res = run_init_cli("adopt", str(hybrid), "--stack", "rust", "--no-git", env=env)
    assert ok_res.returncode == 0, ok_res.stdout + ok_res.stderr
    assert read_gate_json(hybrid)["stack"] == "rust"
    assert not (hybrid / "src" / "lib.rs").exists()




