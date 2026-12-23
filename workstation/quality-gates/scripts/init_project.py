#!/usr/bin/env python3
"""Initialize and upgrade quality gates for Python, TypeScript, and Rust projects."""

from __future__ import annotations

import argparse
import hashlib
import json
import keyword
import os
import re
import shutil
import subprocess  # noqa: S404  # justify: Run git commands during project setup.
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

TEMPLATE_VERSION = "2.0.0"
SCHEMA_VERSION = 2
VALID_STACKS = ("python", "ts", "rust")
VALID_TIERS = ("basic", "standard", "full")
TIER_RANK: dict[str, int] = {"basic": 0, "standard": 1, "full": 2}
DEFAULT_COVERAGE_FLOOR = 70
ADOPT_AGENTS_BEGIN = "<!-- quality-gates:adopt:begin -->"
ADOPT_AGENTS_END = "<!-- quality-gates:adopt:end -->"

ACTION_CHECKOUT_SHA = "11bd71901bbe5b1630ceea73d27597364c9af683"  # v4.2.2
ACTION_SETUP_PYTHON_SHA = "a26af69be951a213d495a4c3e4e4022e16d87065"  # v5.6.0
ACTION_SETUP_NODE_SHA = "49933ea5288caeca8642d1e84afbd3f7d6820020"  # v4.4.0

RUST_LLVM_COV_STEP = (
    "      - name: Install cargo-llvm-cov\n"
    "        run: cargo install cargo-llvm-cov --locked\n"
)


def utc_timestamp() -> str:
    """Return the current UTC timestamp in ISO-8601 format."""
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


def sanitize_dist_name(raw_name: str) -> str:
    """Convert a directory name to a lowercase hyphenated package name."""
    cleaned = re.sub(r"[^a-z0-9-]+", "-", raw_name.lower()).strip("-")
    return cleaned or "project"


def sanitize_package_name(raw_name: str) -> str:
    """Convert a directory name to a valid lowercase Python identifier."""
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw_name.lower()).strip("_")
    if not cleaned:
        return "project"
    if cleaned[0].isdigit() or keyword.iskeyword(cleaned):
        return f"pkg_{cleaned}"
    return cleaned


def sanitize_crate_name(raw_name: str) -> str:
    """Convert a directory name to a valid lowercase Rust crate name."""
    cleaned = re.sub(r"[^a-z0-9_]+", "_", raw_name.lower()).strip("_")
    if not cleaned:
        return "project"
    if cleaned[0].isdigit():
        return f"pkg_{cleaned}"
    return cleaned


def write_utf8_lf(dest: Path, content: str) -> None:
    """Write text to dest using UTF-8 encoding and LF line endings."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write(content)


def write_managed_file(
    target_dir: Path, rel_path: str, content: str, force: bool
) -> Path:
    """Write a UTF-8 LF file unless it exists and force is False."""
    dest = target_dir / rel_path
    if dest.exists() and not force:
        print(f"SKIP (exists): {rel_path}")
        return dest
    write_utf8_lf(dest, content)
    return dest


def render_gate_tier_json(
    stack: str,
    tier: str,
    isolated: bool,
    verify_sha256: str,
    ui: bool = False,
    ci_workflow: str | None = None,
) -> str:
    """Build the initial .gate-tier.json document."""
    payload: dict[str, object] = {
        "schema_version": SCHEMA_VERSION,
        "template_version": TEMPLATE_VERSION,
        "verify_sha256": verify_sha256,
        "stack": stack,
        "tier": tier,
        "isolated": isolated,
        "coverage_floor": DEFAULT_COVERAGE_FLOOR,
        "history": [
            {
                "timestamp": utc_timestamp(),
                "action": "init",
                "from_tier": None,
                "to_tier": tier,
                "reason": "Initial project setup.",
            }
        ],
    }
    if ui:
        payload["ui"] = True
        payload["design_system"] = "m3-dtcg"
    if ci_workflow and ci_workflow != ".github/workflows/ci.yml":
        payload["ci_workflow"] = ci_workflow
    return json.dumps(payload, indent=2) + "\n"


def render_ci_yml(stack: str, tier: str) -> str:
    """Build the GitHub Actions workflow for the selected stack and tier."""
    lines = [
        "name: Quality Gates",
        "",
        "on:",
        "  push:",
        "  pull_request:",
        "",
        "permissions:",
        "  contents: read",
        "",
        "concurrency:",
        "  group: ${{ github.workflow }}-${{ github.ref }}",
        "  cancel-in-progress: true",
        "",
        "env:",
        '  CI: "true"',
        f"  GATE_TIER: {tier}",
        "",
        "jobs:",
        "  verify:",
        "    runs-on: ubuntu-latest",
        "    timeout-minutes: 10",
        "    steps:",
        f"      - uses: actions/checkout@{ACTION_CHECKOUT_SHA} # v4.2.2",
        "        with:",
        "          fetch-depth: 0",
        f"      - uses: actions/setup-python@{ACTION_SETUP_PYTHON_SHA} # v5.6.0",
        "        with:",
        '          python-version: "3.12"',
    ]
    if stack == "python":
        lines.extend(
            [
                "      - name: Install Python tools",
                "        run: |",
                "          python -m pip install --upgrade pip",
                "          python -m pip install ruff mypy pytest pytest-cov",
                "      - name: Run quality gates",
                "        run: python scripts/verify.py",
            ]
        )
    elif stack == "ts":
        lines.extend(
            [
                f"      - uses: actions/setup-node@{ACTION_SETUP_NODE_SHA} # v4.4.0",
                "        with:",
                '          node-version: "22"',
                "      - name: Install Node dependencies",
                "        run: if [ -f package-lock.json ]; then npm ci; else npm install; fi",
                "      - name: Run quality gates",
                "        run: python3 scripts/verify.py",
            ]
        )
    else:
        lines.extend(
            [
                "      - name: Install Rust toolchain",
                "        run: |",
                "          rustup toolchain install stable --profile minimal --component clippy,rustfmt",
                "          rustup default stable",
            ]
        )
        if tier == "full":
            lines.extend(
                [
                    "      - name: Install cargo-llvm-cov",
                    "        run: cargo install cargo-llvm-cov --locked",
                ]
            )
        lines.extend(
            [
                "      - name: Run quality gates",
                "        run: python3 scripts/verify.py",
            ]
        )
    py_cmd = "python" if stack == "python" else "python3"
    lines.extend(
        [
            "      - name: Check protected gate configs on pull requests",
            "        if: github.event_name == 'pull_request'",
            "        env:",
            "          BASE_REF: ${{ github.base_ref }}",
            "        run: |",
            '          git show "origin/${BASE_REF}:scripts/verify.py" > /tmp/base_verify.py',
            f'          {py_cmd} /tmp/base_verify.py --root . --diff-check "origin/${{BASE_REF}}"',
        ]
    )
    return "\n".join(lines) + "\n"


def render_pyproject_toml(dist_name: str) -> str:
    """Build a strict pyproject.toml file for Python projects."""
    return (
        "[build-system]\n"
        'requires = ["setuptools>=68"]\n'
        'build-backend = "setuptools.build_meta"\n'
        "\n"
        "[project]\n"
        f'name = "{dist_name}"\n'
        'version = "0.1.0"\n'
        'requires-python = ">=3.10"\n'
        "\n"
        "[dependency-groups]\n"
        'dev = ["ruff", "mypy", "pytest", "pytest-cov"]\n'
        "\n"
        "[tool.setuptools.packages.find]\n"
        'where = ["src"]\n'
        "\n"
        "[tool.ruff]\n"
        'target-version = "py310"\n'
        "line-length = 100\n"
        "\n"
        "[tool.ruff.lint]\n"
        'select = ["E722", "F", "B", "UP", "SIM", "BLE", "S", "I"]\n'
        "\n"
        "[tool.ruff.lint.per-file-ignores]\n"
        '"tests/*" = ["S101"]\n'
        '"scripts/verify.py" = ["S404", "S603"]\n'
        "\n"
        "[tool.mypy]\n"
        'python_version = "3.10"\n'
        "strict = true\n"
        'mypy_path = "src"\n'
        "warn_unused_ignores = true\n"
        "\n"
        "[[tool.mypy.overrides]]\n"
        'module = ["tests.*"]\n'
        "disallow_untyped_defs = false\n"
        "\n"
        "[tool.pytest.ini_options]\n"
        'testpaths = ["tests"]\n'
        'pythonpath = ["src"]\n'
        'addopts = ["-q", "--basetemp=.pytest_cache/tmp"]\n'
        "\n"
        "[tool.coverage.run]\n"
        'omit = ["scripts/verify.py", "tests/*"]\n'
    )


def render_python_init_py() -> str:
    """Build the starter Python package module."""
    return (
        '"""Core package module."""\n'
        "\n"
        "\n"
        "def health() -> str:\n"
        '    """Return the service health status string."""\n'
        '    return "ok"\n'
    )


def render_python_test_smoke_py(pkg_name: str) -> str:
    """Build the starter Python smoke test module."""
    return (
        '"""Smoke tests for package health."""\n'
        "\n"
        f"from {pkg_name} import health\n"
        "\n"
        "\n"
        "def test_health_returns_ok() -> None:\n"
        '    """Verify health returns ok."""\n'
        '    assert health() == "ok"\n'
    )


def render_tsconfig_json() -> str:
    """Build a strict tsconfig.json file for TypeScript projects."""
    payload = {
        "compilerOptions": {
            "strict": True,
            "noUncheckedIndexedAccess": True,
            "noImplicitReturns": True,
            "noEmit": True,
            "allowJs": True,
            "checkJs": False,
            "target": "ES2022",
            "module": "NodeNext",
            "moduleResolution": "NodeNext",
            "skipLibCheck": True,
        },
        "include": ["src", "tests"],
    }
    return json.dumps(payload, indent=2) + "\n"


def render_package_json(dist_name: str) -> str:
    """Build a package.json file with standard verification scripts."""
    payload = {
        "name": dist_name,
        "version": "0.1.0",
        "private": True,
        "type": "module",
        "scripts": {
            "verify": "python3 scripts/verify.py",
            "lint": "eslint .",
            "typecheck": "tsc --noEmit",
            "test": "node --test",
        },
        "devDependencies": {
            "@eslint/js": "^9.0.0",
            "eslint": "^9.0.0",
            "typescript": "^5.0.0",
            "typescript-eslint": "^8.0.0",
        },
    }
    return json.dumps(payload, indent=2) + "\n"


def render_eslint_config_mjs() -> str:
    """Build the flat ESLint configuration file."""
    return (
        'import js from "@eslint/js";\n'
        'import tseslint from "typescript-eslint";\n'
        "\n"
        "export default [\n"
        "  {\n"
        '    ignores: ["node_modules/**", "dist/**", "build/**", "coverage/**", "scripts/**"],\n'
        "  },\n"
        "  js.configs.recommended,\n"
        "  ...tseslint.configs.recommended,\n"
        "];\n"
    )


def render_ts_index_mjs() -> str:
    """Build the starter TypeScript-compatible ESM module."""
    return (
        "/**\n"
        " * Return the service health status string.\n"
        " * @returns {string}\n"
        " */\n"
        "export function health() {\n"
        '  return "ok";\n'
        "}\n"
    )


def render_ts_smoke_test_mjs() -> str:
    """Build the starter Node test file."""
    return (
        'import assert from "node:assert/strict";\n'
        'import test from "node:test";\n'
        'import { health } from "../src/index.mjs";\n'
        "\n"
        'test("health returns ok", () => {\n'
        '  assert.equal(health(), "ok");\n'
        "});\n"
    )


def render_cargo_toml(crate_name: str) -> str:
    """Build a strict Cargo.toml file for Rust projects."""
    return (
        "[package]\n"
        f'name = "{crate_name}"\n'
        'version = "0.1.0"\n'
        'edition = "2021"\n'
        "\n"
        "[lints.clippy]\n"
        'all = "deny"\n'
        'unwrap_used = "deny"\n'
        'expect_used = "deny"\n'
    )


def render_clippy_toml() -> str:
    """Build the clippy.toml configuration file."""
    return "allow-unwrap-in-tests = true\n"


def render_rust_lib_rs() -> str:
    """Build the starter Rust library module with one unit test."""
    return (
        "//! Core library module.\n"
        "\n"
        "/// Return the service health status string.\n"
        "pub fn health() -> &'static str {\n"
        '    "ok"\n'
        "}\n"
        "\n"
        "#[cfg(test)]\n"
        "mod tests {\n"
        "    use super::health;\n"
        "\n"
        "    #[test]\n"
        "    fn health_returns_ok() {\n"
        '        assert_eq!(health(), "ok");\n'
        "    }\n"
        "}\n"
    )


def render_gitignore() -> str:
    """Build the standard .gitignore file."""
    return (
        ".env\n"
        ".env.*\n"
        "!.env.example\n"
        "!.env.sample\n"
        "!.env.template\n"
        ".private-project\n"
        "*.pem\n"
        "*.key\n"
        "secrets.*\n"
        "__pycache__/\n"
        "*.py[cod]\n"
        "*.egg-info/\n"
        ".venv/\n"
        "venv/\n"
        ".pytest_cache/\n"
        ".mypy_cache/\n"
        ".ruff_cache/\n"
        ".coverage\n"
        "coverage.xml\n"
        "htmlcov/\n"
        "node_modules/\n"
        "dist/\n"
        "build/\n"
        "coverage/\n"
        "target/\n"
        ".DS_Store\n"
        "Thumbs.db\n"
    )


def render_gitattributes() -> str:
    """Build the .gitattributes file for consistent LF line endings."""
    return "* text=auto eol=lf\n*.sh text eol=lf\n"


def render_codeowners(stack: str, ui: bool = False) -> str:
    """Build the .github/CODEOWNERS file for gate configuration protection."""
    lines = [
        "/.gate-tier.json @owners",
        "/scripts/verify.py @owners",
        "/.github/ @owners",
    ]
    if ui:
        lines.extend(
            [
                "/design/tokens.json @owners",
                "/design/tokens.css @owners",
            ]
        )
    if stack == "python":
        lines.append("/pyproject.toml @owners")
    elif stack == "ts":
        lines.extend(
            [
                "/tsconfig.json @owners",
                "/eslint.config.mjs @owners",
                "/package.json @owners",
            ]
        )
    elif stack == "rust":
        lines.extend(
            [
                "/Cargo.toml @owners",
                "/clippy.toml @owners",
            ]
        )
    return "\n".join(lines) + "\n"


def render_branch_protection_md() -> str:
    """Build the branch protection helper command document."""
    return (
        "# Branch Protection\n"
        "\n"
        "Require the `verify` status check on `main` to block `--no-verify` bypasses:\n"
        "\n"
        "```sh\n"
        "gh api --method PUT repos/{owner}/{repo}/branches/main/protection \\\n"
        '  -f required_status_checks[strict]=true \\\n'
        '  -f "required_status_checks[contexts][]=verify" \\\n'
        "  -F enforce_admins=true\n"
        "```\n"
    )


def _dtcg_srgb(hex_color: str) -> dict[str, object]:
    """Build a W3C DTCG v2025.10 sRGB color value object from #RRGGBB."""
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16) / 255.0, int(h[2:4], 16) / 255.0, int(h[4:6], 16) / 255.0
    return {
        "$type": "color",
        "$value": {
            "colorSpace": "srgb",
            "components": [round(r, 6), round(g, 6), round(b, 6)],
            "hex": f"#{h.lower()}",
        },
    }


def _dtcg_dim(value: int | float, unit: str) -> dict[str, object]:
    """Build a W3C DTCG v2025.10 dimension token."""
    return {"$type": "dimension", "$value": {"value": value, "unit": unit}}


def _dtcg_dur(value: int | float, unit: str = "ms") -> dict[str, object]:
    """Build a W3C DTCG v2025.10 duration token."""
    return {"$type": "duration", "$value": {"value": value, "unit": unit}}


def render_design_tokens_json() -> str:
    """Build W3C DTCG v2025.10 tokens implementing Material Design 3 light and dark roles."""
    tokens: dict[str, object] = {
        "$description": (
            "W3C DTCG v2025.10 baseline (newer official editions supersede) for Material Design 3 "
            "semantic tokens with WCAG 2.2 AA/AAA verified contrast pairs."
        ),
        "ref": {
            "palette": {
                "white": _dtcg_srgb("#ffffff"),
                "neutral-4": _dtcg_srgb("#0c0e13"),
                "neutral-6": _dtcg_srgb("#111318"),
                "neutral-10": _dtcg_srgb("#191c20"),
                "neutral-12": _dtcg_srgb("#1d2024"),
                "neutral-17": _dtcg_srgb("#282a2f"),
                "neutral-22": _dtcg_srgb("#33353a"),
                "neutral-30": _dtcg_srgb("#43474e"),
                "neutral-50": _dtcg_srgb("#6e737c"),
                "neutral-60": _dtcg_srgb("#8e9099"),
                "neutral-80": _dtcg_srgb("#c4c6d0"),
                "neutral-87": _dtcg_srgb("#dfe5ef"),
                "neutral-90": _dtcg_srgb("#e2e2e9"),
                "neutral-92": _dtcg_srgb("#e6ebf3"),
                "neutral-94": _dtcg_srgb("#edf1f7"),
                "neutral-96": _dtcg_srgb("#f4f6fa"),
                "neutral-98": _dtcg_srgb("#fbfcfd"),
                "primary-10": _dtcg_srgb("#001a41"),
                "primary-20": _dtcg_srgb("#002e69"),
                "primary-30": _dtcg_srgb("#004494"),
                "primary-40": _dtcg_srgb("#1b56b3"),
                "primary-80": _dtcg_srgb("#adc6ff"),
                "primary-90": _dtcg_srgb("#d8e2ff"),
                "secondary-20": _dtcg_srgb("#233144"),
                "secondary-40": _dtcg_srgb("#4d5c73"),
                "secondary-80": _dtcg_srgb("#bcc7dc"),
                "error-10": _dtcg_srgb("#410002"),
                "error-20": _dtcg_srgb("#690005"),
                "error-30": _dtcg_srgb("#93000a"),
                "error-40": _dtcg_srgb("#ba1a1a"),
                "error-80": _dtcg_srgb("#ffb4ab"),
                "error-90": _dtcg_srgb("#ffdad6"),
                "outline-var-light": _dtcg_srgb("#c3c7cf"),
                "outline-var-dark": _dtcg_srgb("#44474f"),
            }
        },
        "sys": {
            "color": {
                "light": {
                    "surface": {"$type": "color", "$value": "{ref.palette.neutral-98}"},
                    "surface-container-lowest": {"$type": "color", "$value": "{ref.palette.white}"},
                    "surface-container-low": {"$type": "color", "$value": "{ref.palette.neutral-96}"},
                    "surface-container": {"$type": "color", "$value": "{ref.palette.neutral-94}"},
                    "surface-container-high": {"$type": "color", "$value": "{ref.palette.neutral-92}"},
                    "surface-container-highest": {"$type": "color", "$value": "{ref.palette.neutral-87}"},
                    "on-surface": {"$type": "color", "$value": "{ref.palette.neutral-10}"},
                    "on-surface-variant": {"$type": "color", "$value": "{ref.palette.neutral-30}"},
                    "primary": {"$type": "color", "$value": "{ref.palette.primary-40}"},
                    "on-primary": {"$type": "color", "$value": "{ref.palette.white}"},
                    "primary-container": {"$type": "color", "$value": "{ref.palette.primary-90}"},
                    "on-primary-container": {"$type": "color", "$value": "{ref.palette.primary-10}"},
                    "secondary": {"$type": "color", "$value": "{ref.palette.secondary-40}"},
                    "on-secondary": {"$type": "color", "$value": "{ref.palette.white}"},
                    "error": {"$type": "color", "$value": "{ref.palette.error-40}"},
                    "on-error": {"$type": "color", "$value": "{ref.palette.white}"},
                    "error-container": {"$type": "color", "$value": "{ref.palette.error-90}"},
                    "on-error-container": {"$type": "color", "$value": "{ref.palette.error-10}"},
                    "outline": {"$type": "color", "$value": "{ref.palette.neutral-50}"},
                    "outline-variant": {"$type": "color", "$value": "{ref.palette.outline-var-light}"},
                    "focus-ring": {"$type": "color", "$value": "{ref.palette.primary-40}"},
                },
                "dark": {
                    "surface": {"$type": "color", "$value": "{ref.palette.neutral-6}"},
                    "surface-container-lowest": {"$type": "color", "$value": "{ref.palette.neutral-4}"},
                    "surface-container-low": {"$type": "color", "$value": "{ref.palette.neutral-10}"},
                    "surface-container": {"$type": "color", "$value": "{ref.palette.neutral-12}"},
                    "surface-container-high": {"$type": "color", "$value": "{ref.palette.neutral-17}"},
                    "surface-container-highest": {"$type": "color", "$value": "{ref.palette.neutral-22}"},
                    "on-surface": {"$type": "color", "$value": "{ref.palette.neutral-90}"},
                    "on-surface-variant": {"$type": "color", "$value": "{ref.palette.neutral-80}"},
                    "primary": {"$type": "color", "$value": "{ref.palette.primary-80}"},
                    "on-primary": {"$type": "color", "$value": "{ref.palette.primary-20}"},
                    "primary-container": {"$type": "color", "$value": "{ref.palette.primary-30}"},
                    "on-primary-container": {"$type": "color", "$value": "{ref.palette.primary-90}"},
                    "secondary": {"$type": "color", "$value": "{ref.palette.secondary-80}"},
                    "on-secondary": {"$type": "color", "$value": "{ref.palette.secondary-20}"},
                    "error": {"$type": "color", "$value": "{ref.palette.error-80}"},
                    "on-error": {"$type": "color", "$value": "{ref.palette.error-20}"},
                    "error-container": {"$type": "color", "$value": "{ref.palette.error-30}"},
                    "on-error-container": {"$type": "color", "$value": "{ref.palette.error-90}"},
                    "outline": {"$type": "color", "$value": "{ref.palette.neutral-60}"},
                    "outline-variant": {"$type": "color", "$value": "{ref.palette.outline-var-dark}"},
                    "focus-ring": {"$type": "color", "$value": "{ref.palette.primary-80}"},
                },
            },
            "space": {
                "1": _dtcg_dim(4, "px"),
                "2": _dtcg_dim(8, "px"),
                "3": _dtcg_dim(12, "px"),
                "4": _dtcg_dim(16, "px"),
                "6": _dtcg_dim(24, "px"),
                "8": _dtcg_dim(32, "px"),
                "12": _dtcg_dim(48, "px"),
            },
            "shape": {
                "none": _dtcg_dim(0, "px"),
                "xs": _dtcg_dim(4, "px"),
                "sm": _dtcg_dim(8, "px"),
                "md": _dtcg_dim(12, "px"),
                "lg": _dtcg_dim(16, "px"),
                "full": _dtcg_dim(9999, "px"),
            },
            "typescale": {
                "font-brand": {"$type": "fontFamily", "$value": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"},
                "font-plain": {"$type": "fontFamily", "$value": "system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"},
                "display-size": _dtcg_dim(2.25, "rem"),
                "headline-size": _dtcg_dim(1.75, "rem"),
                "title-size": _dtcg_dim(1.25, "rem"),
                "body-size": _dtcg_dim(1, "rem"),
                "label-size": _dtcg_dim(0.875, "rem"),
            },
            "state": {
                "hover-opacity": {"$type": "number", "$value": 0.08},
                "focus-opacity": {"$type": "number", "$value": 0.12},
                "pressed-opacity": {"$type": "number", "$value": 0.12},
                "touch-target-min": _dtcg_dim(44, "px"),
                "focus-width": _dtcg_dim(2, "px"),
                "focus-offset": _dtcg_dim(2, "px"),
            },
            "motion": {
                "duration-short": _dtcg_dur(150, "ms"),
                "duration-medium": _dtcg_dur(250, "ms"),
                "easing-standard": {"$type": "cubicBezier", "$value": [0.2, 0.0, 0.0, 1.0]},
            },
        },
    }
    return json.dumps(tokens, indent=2) + "\n"


def _resolve_token_css_val(data: dict[str, object], raw_val: object) -> str:
    """Resolve one W3C DTCG v2025.10 token value or {alias} into a CSS value string."""
    if isinstance(raw_val, str) and raw_val.startswith("{") and raw_val.endswith("}"):
        cur: object = data
        for part in raw_val[1:-1].split("."):
            if not isinstance(cur, dict) or part not in cur:
                raise ValueError(f"Unresolved token alias: {raw_val}")
            cur = cur[part]
        if isinstance(cur, dict) and "$value" in cur:
            return _resolve_token_css_val(data, cur["$value"])
        raise ValueError(f"Invalid alias target: {raw_val}")
    if isinstance(raw_val, dict):
        if "hex" in raw_val and isinstance(raw_val["hex"], str):
            return raw_val["hex"]
        if "value" in raw_val and "unit" in raw_val:
            return f"{raw_val['value']}{raw_val['unit']}"
    if isinstance(raw_val, list):
        return f"cubic-bezier({', '.join(str(x) for x in raw_val)})"
    return str(raw_val)


def render_design_tokens_css(tokens_json_text: str | None = None) -> str:
    """Derive Material Design 3 semantic CSS variables directly from design/tokens.json."""
    data = json.loads(tokens_json_text or render_design_tokens_json())
    sys_node = data["sys"]
    light_colors = sys_node["color"]["light"]
    dark_colors = sys_node["color"]["dark"]

    root_lines = ["  color-scheme: light dark;"]
    for name, tok in light_colors.items():
        root_lines.append(f"  --md-sys-color-{name}: {_resolve_token_css_val(data, tok['$value'])};")
    for group_name in ("space", "shape", "typescale", "state", "motion"):
        for name, tok in sys_node[group_name].items():
            root_lines.append(
                f"  --md-sys-{group_name}-{name}: {_resolve_token_css_val(data, tok['$value'])};"
            )

    dark_lines = [
        f"  --md-sys-color-{name}: {_resolve_token_css_val(data, tok['$value'])};"
        for name, tok in dark_colors.items()
    ]
    dark_media = "\n".join("  " + line for line in dark_lines)
    dark_attr = "\n".join(dark_lines)

    return (
        "/* Derived directly from design/tokens.json (W3C DTCG v2025.10 Material Design 3). */\n"
        ":root {\n"
        + "\n".join(root_lines)
        + "\n}\n\n"
        "@media (prefers-color-scheme: dark) {\n"
        "  :root:not([data-theme='light']) {\n"
        + dark_media
        + "\n  }\n"
        "}\n\n"
        "[data-theme='dark'] {\n"
        + dark_attr
        + "\n}\n\n"
        ":focus-visible {\n"
        "  outline: var(--md-sys-state-focus-width) solid var(--md-sys-color-focus-ring);\n"
        "  outline-offset: var(--md-sys-state-focus-offset);\n"
        "  scroll-margin-top: 96px;\n"
        "}\n\n"
        "@media (prefers-reduced-motion: reduce) {\n"
        "  :root {\n"
        "    --md-sys-motion-duration-short: 0ms;\n"
        "    --md-sys-motion-duration-medium: 0ms;\n"
        "  }\n"
        "  *, *::before, *::after {\n"
        "    animation-duration: 0.01ms !important;\n"
        "    animation-iteration-count: 1 !important;\n"
        "    transition-duration: 0.01ms !important;\n"
        "    scroll-behavior: auto !important;\n"
        "  }\n"
        "}\n"
    )


def render_acceptance_md(ui: bool = False) -> str:
    """Build the ACCEPTANCE.md file with clear sections."""
    base = (
        "# Acceptance Scope\n"
        "\n"
        "## 1. Committed requirements\n"
        "- Run `python scripts/verify.py` (or `python3 scripts/verify.py`) and get exit code `0`.\n"
        "- Keep secrets out of files and out of staged git objects.\n"
        "- Keep CI workflows free of silent-exit options and unguarded pipes.\n"
        "\n"
        "## 2. Working hypotheses\n"
        "- Active checks match the stack and tier declared in `.gate-tier.json`.\n"
        "- Required local tools are installed for the selected project stack.\n"
        "\n"
        "## 3. Delegated freedom\n"
        "- Choose internal module layout and helper names inside tier rules.\n"
        "- Add source files and tests that pass all strict checks.\n"
        "\n"
        "## 4. Must fail loudly\n"
        "- Invalid, tampered, or missing `.gate-tier.json` configuration.\n"
        "- Hardcoded secrets, staged `.env` files, or CI bypass patterns.\n"
        "- Zero collected tests on `standard` or `full` tiers.\n"
        "- Coverage below `coverage_floor` on the `full` tier.\n"
        "\n"
        "## 5. Out of scope\n"
        "- Automatic installation of language toolchains or third-party packages.\n"
        "- Secret bypass flags or silent failure overrides.\n"
        "\n"
        "## Abuse cases & trust boundaries\n"
        "- State unbreakable invariants (tenant/object ownership, state-machine order, "
        "idempotency, fail-closed auth) before coding and enforce them at the server/DB boundary.\n"
        "- Map trust boundaries (client, API, worker, DB, external); "
        "validate on the receiving side.\n"
        "- Test AuthN vs AuthZ separately on every sensitive route: unauthenticated (`401`), "
        "wrong-user/wrong-tenant IDOR/BOLA (`403`/`404`), wrong-role BFLA (`403`), and mass assignment.\n"
        "- Enforce CSRF, session rotation/revocation, explicit CORS, SSRF private-IP blocking, "
        "webhook HMAC+replay checks, DB atomic/CAS concurrency (no TOCTOU), and spend/payload bounds.\n"
        "- Record 2-3 product-specific adversary abuse cases "
        "and prove each fails safely in tests.\n"
        "- Run an independent review with a different model family before production release.\n"
        "- Refresh live standards (OWASP Secure Product Design, OWASP ASVS/API Top 10, "
        "OpenAPI/RFC 9457, OpenTelemetry, ISO 27701 — newer live edition supersedes); "
        "log URL and date, or `not verified`.\n"
    )
    if ui:
        base += (
            "\n"
            "## UX & UI design gates\n"
            "- Design tokens live in `design/tokens.json` (W3C DTCG v2025.10, Material Design 3) "
            "and `design/tokens.css`; use semantic CSS variables instead of stray hex colors.\n"
            "- Enforce W3C WCAG 2.2 AA (`4.5:1` text, `3:1` UI/focus, `2.4.11` Focus Not Obscured, "
            "`2.5.8` `24x24` floor / `44x44` target, `320px` reflow, `prefers-reduced-motion`) "
            "and WAI-ARIA APG native-first semantics.\n"
            "- Design all nine UX states (empty, loading, partial, error, offline, slow, disabled, "
            "success, first-time) and verify Core Web Vitals (`LCP <= 2.5s`, `INP <= 200ms`, `CLS <= 0.1`).\n"
        )
    return base


def render_agents_md() -> str:
    """Build the compact AGENTS.md file with 22 lines or fewer."""
    return (
        "# Agent Rules\n"
        "\n"
        "Read `ACCEPTANCE.md` and `.gate-tier.json` before you make changes.\n"
        "\n"
        "## Verification\n"
        "- Run `python3 scripts/verify.py` (or `python scripts/verify.py`) after each change.\n"
        "- Confirm exit code `0` with real output before handoff.\n"
        "- Never bypass hooks, suppress warnings without justification, or silence failures.\n"
        "- On each project, refresh live primary standards and tool docs when network and\n"
        "  confidentiality allow (not stale rules), "
        "and test every abuse case and failure path brutally.\n"
        "\n"
        "## Tooling\n"
        "- Use standard stack tools and keep all files portable.\n"
        "- Never commit secrets, `.env` files, or private host paths.\n"
        "\n"
        "## Quality Tiers\n"
        "- Keep `.gate-tier.json`, `scripts/verify.py`, and `.github/` aligned.\n"
        "- Never lower `tier` or `coverage_floor` without explicit approval.\n"
    )


def render_pre_commit_hook() -> str:
    """Build the POSIX sh pre-commit hook script."""
    return (
        "#!/bin/sh\n"
        "set -eu\n"
        "\n"
        'PYTHON_BIN=""\n'
        "for candidate in .venv/Scripts/python.exe .venv/bin/python; do\n"
        '  if [ -f "$candidate" ]; then\n'
        '    if "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then\n'
        '      PYTHON_BIN="$candidate"\n'
        "      break\n"
        "    fi\n"
        "  fi\n"
        "done\n"
        "\n"
        'if [ -z "$PYTHON_BIN" ]; then\n'
        "  for candidate in python3 python; do\n"
        '    if command -v "$candidate" >/dev/null 2>&1; then\n'
        '      if "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >/dev/null 2>&1; then\n'
        '        PYTHON_BIN="$candidate"\n'
        "        break\n"
        "      fi\n"
        "    fi\n"
        "  done\n"
        "fi\n"
        "\n"
        'if [ -z "$PYTHON_BIN" ]; then\n'
        '  echo "FAIL: Python 3.10 or newer is required to run pre-commit checks." >&2\n'
        "  exit 1\n"
        "fi\n"
        "\n"
        'exec "$PYTHON_BIN" scripts/verify.py --pre-commit\n'
    )


def render_verify_py(tier: str) -> str:
    """Build the standalone scripts/verify.py verification runner."""
    template = r'''#!/usr/bin/env python3
"""Verify project quality gates for the configured stack and tier."""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tokenize
from dataclasses import dataclass
from pathlib import Path

DEFAULT_TIER = "__DEFAULT_TIER__"
VALID_STACKS = frozenset({"python", "ts", "rust"})
VALID_TIERS = frozenset({"basic", "standard", "full"})
TIER_RANK: dict[str, int] = {"basic": 0, "standard": 1, "full": 2}
DEFAULT_COVERAGE_FLOOR = 70
VERIFY_REL_PATH = "scripts/verify.py"
ALLOWED_ENV_NAMES = frozenset({".env.example", ".env.sample", ".env.template"})
SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "target",
        ".venv",
        "venv",
        "__pycache__",
        ".mypy_cache",
        ".ruff_cache",
        ".pytest_cache",
        "dist",
        "build",
        "coverage",
        "htmlcov",
    }
)

_DB_SCHEMES = r"postgres|postgresql|mysql|mongodb|mongodb\+srv|redis"
_DB_URI_PATTERN = re.compile(r"(?i)\b(?:" + _DB_SCHEMES + ")://" + r"[^\s:@/]+:[^\s@/]+@")
_BEARER_PATTERN = re.compile(r"(?i)\bbearer" + r"\s+([A-Za-z0-9._~+/=-]{20,})")
_CRED_ASSIGN_PATTERN = re.compile(
    r"(?i)\b[A-Z0-9_]*(?:API_"
    + "KEY|SEC"
    + "RET|PASS"
    + "WORD|TOK"
    + r"EN)\s*[:=]\s*[\"']([^\"'\s]{12,})[\"']"
)
_PLACEHOLDER_PREFIXES = (
    "changeme",
    "placeholder",
    "example",
    "dummy",
    "your_",
    "test_",
    "fake_",
    "mock_",
    "xxx",
    "000",
    "${",
    "env(",
    "os.environ",
    "process.env",
)

# Concatenate literals so this file never matches its own secret rules.
SECRET_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("private-key-header", re.compile("-----BEGIN " + "[A-Z0-9 ]*PRIVATE KEY-----")),
    ("aws-access-key", re.compile(r"\b(?:AKIA|ASIA)" + "[0-9A-Z]{16}")),
    (
        "aws-secret-key",
        re.compile(r"(?i)aws_sec" + r"ret_access_key\s*[:=]\s*[\"']?[A-Za-z0-9/+=]{30,}"),
    ),
    ("db-uri-credentials", _DB_URI_PATTERN),
    (
        "jwt-token",
        re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\." + r"eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"),
    ),
    ("google-api-key", re.compile(r"\bAIza" + "[0-9A-Za-z_-]{35}")),
    ("huggingface-token", re.compile(r"\bhf_" + "[A-Za-z0-9]{20,}")),
    ("gitlab-token", re.compile(r"\bglpat-" + "[A-Za-z0-9_-]{20,}")),
    ("stripe-live-key", re.compile(r"\b(?:rk|sk)_live_" + "[0-9A-Za-z]{20,}")),
    ("npm-token", re.compile(r"\bnpm_" + "[A-Za-z0-9]{20,}")),
    ("sk-api-key", re.compile(r"\bsk-" + "[A-Za-z0-9_-]{20,}")),
    ("github-token", re.compile(r"\bgh[pousr]_" + "[A-Za-z0-9]{20,}")),
    ("github-pat", re.compile(r"\bgithub_pat_" + "[A-Za-z0-9_]{22,}")),
    ("slack-token", re.compile(r"\bxox" + "[baprs]-[A-Za-z0-9-]{10,}")),
    ("hardcoded-bearer-token", _BEARER_PATTERN),
)

CI_FORBIDDEN_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "continue-on-error",
        re.compile(r"(?i)continue-on-error\s*:\s*(?:[\"']?true[\"']?\b|\$\{\{)"),
    ),
    ("or-true", re.compile(r"\|\|\s*true\b")),
    ("or-exit-zero", re.compile(r"\|\|\s*exit\s+0\b")),
    ("or-colon", re.compile(r"\|\|\s*:(?=$|\s|;|#)")),
    ("semi-exit-zero", re.compile(r";\s*exit\s+0\b")),
    ("pass-with-no-tests", re.compile(r"--passWithNoTests\b")),
    ("exit-zero-flag", re.compile(r"--exit-zero\b")),
    ("if-always", re.compile(r"(?i)\bif\s*:\s*.*\balways\s*\(\s*\)")),
    ("set-plus-e", re.compile(r"(?:^|[;&\s])set\s+(?:\+e|\+o\s+errexit)(?:\s|$|;|#)")),
)

YAML_BLOCK_SCALAR_RE = re.compile(r"^\s*[^#:\s][^:]*:\s*\|[+-]?\d*(?:\s+#.*)?$")
YAML_STEP_BOUNDARY_RE = re.compile(r"^\s*-\s+")
PIPEFAIL_SET_RE = re.compile(r"\bset\s+-[A-Za-z]*o\s+pipefail\b")
QUOTED_SEGMENT_RE = re.compile(r"""(['"]).*?\1""")
UNGUARDED_PIPE_RE = re.compile(
    r"(?:^|[;&\s])(?:pytest|ruff|mypy|eslint|tsc|node|cargo|python|python3|npm)"
    r"\b[^\n]*(?<!\|)\|(?!\|)"
)
VERIFY_CALL_RE = re.compile(r"scripts/verify\.py\b")

SKIP_TEST_PATTERNS: dict[str, re.Pattern[str]] = {
    "python": re.compile(
        r"@?pytest\.mark\.(?:skip|skipif|xfail)\b|pytest\.skip\("
        r"|unittest\.skip|expectedFailure\b|SkipTest\b"
    ),
    "ts": re.compile(
        r"\bt\.(?:skip|todo)\(|\{\s*(?:skip|todo)\s*:|\.only\("
        r"|\b(?:it|test|describe)\.skip\b|\b(?:it|test|describe)\.todo\(|\bx(?:it|test)\("
    ),
    "rust": re.compile(r"#\[\s*ignore\b|#\[\s*cfg_attr\([^]]*\bignore\b"),
}

SKIP_TEST_EXTENSIONS: dict[str, frozenset[str]] = {
    "python": frozenset({".py"}),
    "ts": frozenset({".js", ".ts", ".jsx", ".tsx", ".mjs", ".cjs"}),
    "rust": frozenset({".rs"}),
}

SUPPRESSION_RE = re.compile(
    r"(?i)#\s*(?:(?:ruff|flake8)\s*:\s*noqa\b|pylint\s*:\s*disable\b|noqa\b|type:\s*ignore\b|pragma:\s*no\s+cover\b)"
)
JUSTIFY_RE = re.compile(r"(?i)justify:\s*\S+")


@dataclass(frozen=True)
class GateConfig:
    """Validated runtime configuration from .gate-tier.json."""

    stack: str
    tier: str
    coverage_floor: float
    ui: bool = False


def load_gate_config(root: Path) -> GateConfig:
    """Load and validate .gate-tier.json from the project root."""
    config_path = root / ".gate-tier.json"
    if not config_path.is_file():
        raise ValueError("Missing .gate-tier.json in project root.")
    try:
        raw_text = config_path.read_text(encoding="utf-8")
        raw_data = json.loads(raw_text)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid .gate-tier.json: {exc}") from exc

    if not isinstance(raw_data, dict):
        raise ValueError(".gate-tier.json must contain a JSON object.")

    stack = raw_data.get("stack")
    if not isinstance(stack, str) or stack not in VALID_STACKS:
        raise ValueError(f"Invalid stack in .gate-tier.json: {stack!r}")

    tier = raw_data.get("tier")
    if not isinstance(tier, str) or tier not in VALID_TIERS:
        raise ValueError(f"Invalid or missing tier in .gate-tier.json: {tier!r}")

    floor_raw = raw_data.get("coverage_floor", DEFAULT_COVERAGE_FLOOR)
    if (
        isinstance(floor_raw, bool)
        or not isinstance(floor_raw, (int, float))
        or not 0 <= float(floor_raw) <= 100
    ):
        raise ValueError(f"Invalid coverage_floor in .gate-tier.json: {floor_raw!r}")

    schema_version = raw_data.get("schema_version", 1)
    if isinstance(schema_version, bool) or not isinstance(schema_version, int):
        raise ValueError(f"Invalid schema_version in .gate-tier.json: {schema_version!r}")
    if schema_version >= 2 and "verify_sha256" not in raw_data:
        raise ValueError("Missing verify_sha256 in .gate-tier.json for schema_version >= 2.")

    if "verify_sha256" in raw_data:
        expected_sha = raw_data.get("verify_sha256")
        if not isinstance(expected_sha, str) or not expected_sha.strip():
            raise ValueError("Invalid verify_sha256 in .gate-tier.json.")
        verify_path = root / VERIFY_REL_PATH
        try:
            actual_sha = hashlib.sha256(verify_path.read_bytes()).hexdigest()
        except OSError as exc:
            raise ValueError(f"Cannot read {VERIFY_REL_PATH}: {exc}") from exc
        if actual_sha.lower() != expected_sha.strip().lower():
            raise ValueError(
                f"{VERIFY_REL_PATH} SHA-256 mismatch against .gate-tier.json verify_sha256."
            )

    env_tier = os.environ.get("GATE_TIER", "").strip()
    if env_tier:
        if env_tier not in VALID_TIERS:
            raise ValueError(f"Invalid GATE_TIER environment value: {env_tier!r}")
        if TIER_RANK[env_tier] > TIER_RANK[tier]:
            raise ValueError(
                f"GATE_TIER env ({env_tier}) is stricter than .gate-tier.json tier ({tier})."
            )
        if TIER_RANK[env_tier] < TIER_RANK[tier]:
            raise ValueError(
                f"GATE_TIER env ({env_tier}) is weaker than .gate-tier.json tier ({tier})."
            )

    ui_raw = raw_data.get("ui", False)
    if not isinstance(ui_raw, bool):
        raise ValueError(f"Invalid ui flag in .gate-tier.json: {ui_raw!r}")

    return GateConfig(stack=stack, tier=tier, coverage_floor=float(floor_raw), ui=ui_raw)


def run_cmd(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run a command in cwd and capture UTF-8 output."""
    return subprocess.run(
        cmd,
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def print_process_output(proc: subprocess.CompletedProcess[str]) -> None:
    """Write captured stdout and stderr when present."""
    if proc.stdout.strip():
        print(proc.stdout.rstrip())
    if proc.stderr.strip():
        print(proc.stderr.rstrip(), file=sys.stderr)


def get_git_bin() -> str | None:
    """Locate the git executable on PATH."""
    return shutil.which("git")


def in_git_work_tree(root: Path) -> bool:
    """Return True when root is inside a git work tree."""
    git_cmd = get_git_bin()
    if git_cmd is None:
        return False
    proc = run_cmd([git_cmd, "rev-parse", "--is-inside-work-tree"], root)
    return proc.returncode == 0 and proc.stdout.strip() == "true"


def git_has_commits(root: Path) -> bool:
    """Return True when the git repository has at least one commit."""
    git_cmd = get_git_bin()
    if git_cmd is None:
        return False
    proc = run_cmd([git_cmd, "rev-parse", "--verify", "HEAD"], root)
    return proc.returncode == 0


def parse_z_paths(raw: bytes) -> list[str]:
    """Parse NUL-delimited relative paths from git output."""
    paths: list[str] = []
    for raw_item in raw.split(b"\x00"):
        if not raw_item:
            continue
        rel = raw_item.decode("utf-8", errors="replace").replace("\\", "/")
        paths.append(rel)
    return sorted(paths)


def parse_raw_z_paths(raw: bytes) -> list[str]:
    """Parse git diff --raw -z output and exclude 160000 gitlink entries."""
    tokens = raw.split(b"\x00")
    paths: list[str] = []
    idx = 0
    while idx < len(tokens):
        meta_raw = tokens[idx]
        idx += 1
        if not meta_raw:
            continue
        meta = meta_raw.decode("utf-8", errors="replace").lstrip(":")
        parts = meta.split()
        if len(parts) < 5 or idx >= len(tokens):
            continue
        old_mode, new_mode, status = parts[0], parts[1], parts[4]
        if status.startswith(("R", "C")):
            if idx + 1 >= len(tokens):
                break
            rel = tokens[idx + 1].decode("utf-8", errors="replace").replace("\\", "/")
            idx += 2
        else:
            rel = tokens[idx].decode("utf-8", errors="replace").replace("\\", "/")
            idx += 1
        if new_mode == "160000" or (status.startswith("D") and old_mode == "160000"):
            continue
        if rel:
            paths.append(rel)
    return sorted(paths)


def get_staged_paths(root: Path, diff_filter: str = "ACMR") -> list[str]:
    """Return sorted staged file paths for the given diff filter."""
    git_cmd = get_git_bin()
    if git_cmd is None:
        raise RuntimeError("git executable is required for staged checks.")
    proc = subprocess.run(
        [
            git_cmd,
            "-c",
            "core.quotepath=false",
            "diff",
            "--cached",
            "--raw",
            "-z",
            f"--diff-filter={diff_filter}",
        ],
        cwd=root,
        capture_output=True,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git diff --cached failed: {err}")
    return parse_raw_z_paths(proc.stdout)


def read_staged_blob(root: Path, rel_path: str) -> bytes:
    """Read raw staged blob bytes for a relative path or raise RuntimeError."""
    git_cmd = get_git_bin()
    if git_cmd is None:
        raise RuntimeError("git executable is required to read staged blobs.")
    proc = subprocess.run(
        [git_cmd, "show", f":{rel_path}"],
        cwd=root,
        capture_output=True,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git show :{rel_path} failed: {err}")
    return proc.stdout


def list_git_files(root: Path) -> list[Path]:
    """List tracked and non-ignored untracked files via git ls-files."""
    git_cmd = get_git_bin()
    if git_cmd is None:
        raise RuntimeError("git executable is required for file listing.")
    proc = subprocess.run(
        [
            git_cmd,
            "-c",
            "core.quotepath=false",
            "ls-files",
            "-z",
            "--cached",
            "--others",
            "--exclude-standard",
        ],
        cwd=root,
        capture_output=True,
    )
    if proc.returncode != 0:
        err = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"git ls-files failed: {err}")
    results: list[Path] = []
    for rel in parse_z_paths(proc.stdout):
        path = root / rel
        if path.is_file():
            results.append(path)
    return results


def walk_project_files(root: Path) -> list[Path]:
    """Walk the directory tree skipping generated tool directories."""
    results: list[Path] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(name for name in dirnames if name not in SKIP_DIRS)
        base = Path(dirpath)
        for filename in sorted(filenames):
            path = base / filename
            if path.is_file():
                results.append(path)
    return results


def iter_project_files(root: Path, git_ready: bool, skip_verify: bool = False) -> list[Path]:
    """Return sorted project files using git ls-files when inside git."""
    raw_files = list_git_files(root) if git_ready else walk_project_files(root)
    if not skip_verify:
        return raw_files
    return [p for p in raw_files if p.relative_to(root).as_posix() != VERIFY_REL_PATH]


def decode_text_bytes(raw: bytes) -> str | None:
    """Decode UTF-8 or UTF-16 text bytes and return None for binary content."""
    if not raw:
        return ""
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        try:
            return raw.decode("utf-16", errors="replace")
        except UnicodeDecodeError:
            return None
    if raw.startswith(b"\xef\xbb\xbf"):
        return raw.decode("utf-8-sig", errors="replace")

    sample = raw[:8192]
    if b"\x00" in sample:
        if len(sample) < 4:
            return None
        even_bytes = sample[0::2]
        odd_bytes = sample[1::2]
        even_zero = even_bytes.count(0) / len(even_bytes)
        odd_zero = odd_bytes.count(0) / len(odd_bytes)
        if odd_zero > 0.30 and even_zero < 0.05:
            return raw.decode("utf-16-le", errors="replace")
        if even_zero > 0.30 and odd_zero < 0.05:
            return raw.decode("utf-16-be", errors="replace")
        return None

    cleaned = raw.replace(b"\x00", b"") if b"\x00" in raw else raw
    return cleaned.decode("utf-8", errors="replace")


def is_forbidden_env_path(rel_path: str) -> bool:
    """Return True if a staged path is a private .env file."""
    name = Path(rel_path).name.lower()
    if name == ".env":
        return True
    return name.startswith(".env.") and name not in ALLOWED_ENV_NAMES


def is_placeholder_value(value: str) -> bool:
    """Return True when a credential match looks like a placeholder."""
    stripped = value.strip()
    lower = stripped.lower()
    if not lower or len(set(lower)) <= 1:
        return True
    if stripped.startswith("<") and stripped.endswith(">"):
        return True
    return lower.startswith(_PLACEHOLDER_PREFIXES)


def scan_secret_bytes(rel_path: str, raw: bytes) -> list[tuple[str, int, str]]:
    """Scan decoded text bytes for hardcoded secret patterns."""
    text = decode_text_bytes(raw)
    if text is None:
        return []
    findings: list[tuple[str, int, str]] = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for rule_name, pattern in SECRET_RULES:
            if rule_name == "hardcoded-bearer-token":
                for bearer_match in pattern.finditer(line):
                    if re.fullmatch(r"[a-z_]+", bearer_match.group(1)) is None:
                        findings.append((rel_path, lineno, rule_name))
                        break
            elif pattern.search(line) is not None:
                findings.append((rel_path, lineno, rule_name))
        for cred_match in _CRED_ASSIGN_PATTERN.finditer(line):
            if not is_placeholder_value(cred_match.group(1)):
                findings.append((rel_path, lineno, "hardcoded-credential-assignment"))
                break
    return findings


def run_gitleaks(root: Path, pre_commit: bool, git_ready: bool) -> tuple[bool, bool]:
    """Run gitleaks when available and return (ran, ok)."""
    gitleaks_cmd = shutil.which("gitleaks")
    if gitleaks_cmd is None:
        return False, True
    if pre_commit:
        if not git_ready:
            return False, True
        cmd = [gitleaks_cmd, "protect", "--staged", "--no-banner", "--redact"]
    else:
        if not git_ready or not git_has_commits(root):
            return False, True
        cmd = [gitleaks_cmd, "detect", "--source", str(root), "--no-banner", "--redact"]
    proc = run_cmd(cmd, root)
    if proc.returncode != 0:
        print_process_output(proc)
        print(f"FAIL: gitleaks reported findings (exit {proc.returncode})")
        return True, False
    return True, True


def check_secrets(root: Path, pre_commit: bool, git_ready: bool) -> bool:
    """Scan staged blobs or project files for secrets and staged .env files."""
    findings: list[tuple[str, int, str]] = []
    scanned_count = 0
    try:
        if pre_commit:
            if not git_ready:
                print("FAIL: --pre-commit requires a git work tree.")
                return False
            staged_paths = get_staged_paths(root, "ACMR")
            env_hits = [rel for rel in staged_paths if is_forbidden_env_path(rel)]
            if env_hits:
                for rel in env_hits:
                    print(f"FAIL: Staged .env file is forbidden: {rel}")
                return False
            for rel in staged_paths:
                blob = read_staged_blob(root, rel)
                scanned_count += 1
                findings.extend(scan_secret_bytes(rel, blob))
        else:
            project_files = iter_project_files(root, git_ready=git_ready, skip_verify=False)
            if git_ready:
                env_hits = [
                    path.relative_to(root).as_posix()
                    for path in project_files
                    if is_forbidden_env_path(path.relative_to(root).as_posix())
                ]
                if env_hits:
                    for rel in env_hits:
                        print(f"FAIL: Tracked or un-gitignored .env file is forbidden: {rel}")
                    return False
            for path in project_files:
                rel = path.relative_to(root).as_posix()
                raw = path.read_bytes()
                scanned_count += 1
                findings.extend(scan_secret_bytes(rel, raw))
    except (OSError, RuntimeError) as exc:
        print(f"FAIL: Secret scan failed: {exc}")
        return False

    gitleaks_ran, gitleaks_ok = run_gitleaks(root, pre_commit, git_ready)
    if findings:
        for rel, lineno, rule_name in findings:
            print(f"FAIL: Secret detected ({rule_name}) in {rel}:{lineno}")
    if findings or not gitleaks_ok:
        return False

    suffix = " + gitleaks" if gitleaks_ran else ""
    print(f"PASS: secret scan ({scanned_count} files{suffix})")
    return True


def is_workflow_rel_path(rel_path: str) -> bool:
    """Return True if a relative path is a GitHub workflow YAML file."""
    prefix = ".github/workflows/"
    if not rel_path.startswith(prefix):
        return False
    rest = rel_path[len(prefix) :]
    if "/" in rest:
        return False
    lower = rest.lower()
    return lower.endswith(".yml") or lower.endswith(".yaml")


def collect_workflows(root: Path, pre_commit: bool, git_ready: bool) -> dict[str, bytes]:
    """Load workflow files from disk and overlay staged changes in pre-commit mode."""
    workflows: dict[str, bytes] = {}
    wf_dir = root / ".github" / "workflows"
    if wf_dir.is_dir():
        for entry in sorted(wf_dir.iterdir()):
            if entry.is_file() and entry.suffix.lower() in {".yml", ".yaml"}:
                rel = entry.relative_to(root).as_posix()
                workflows[rel] = entry.read_bytes()

    if pre_commit and git_ready:
        for rel in get_staged_paths(root, "D"):
            workflows.pop(rel, None)
        for rel in get_staged_paths(root, "ACMR"):
            if is_workflow_rel_path(rel):
                workflows[rel] = read_staged_blob(root, rel)
    return workflows


def scan_workflow_content(rel: str, text: str) -> tuple[list[tuple[str, int, str]], bool]:
    """Scan workflow YAML text for bypasses and verify script invocation."""
    findings: list[tuple[str, int, str]] = []
    pipefail_set = False
    in_jobs = False
    invokes_verify = False

    for lineno, line in enumerate(text.splitlines(), start=1):
        stripped = line.lstrip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(stripped)
        if indent == 0:
            in_jobs = stripped.startswith("jobs:")
            pipefail_set = False
        elif in_jobs and indent <= 2:
            pipefail_set = False
        if YAML_STEP_BOUNDARY_RE.match(line) is not None:
            pipefail_set = False

        if VERIFY_CALL_RE.search(line) is not None:
            invokes_verify = True
        if PIPEFAIL_SET_RE.search(line) is not None:
            pipefail_set = True
        for rule_name, pattern in CI_FORBIDDEN_RULES:
            if pattern.search(line) is not None:
                findings.append((rel, lineno, rule_name))
        if re.search(r"(?i)\bpermissions\s*:\s*write-all\b", line) is not None:
            findings.append((rel, lineno, "permissions-write-all"))
        unquoted_line = QUOTED_SEGMENT_RE.sub('""', line)
        if (
            not pipefail_set
            and not stripped.startswith(("name:", "- name:"))
            and YAML_BLOCK_SCALAR_RE.match(line) is None
            and UNGUARDED_PIPE_RE.search(unquoted_line) is not None
        ):
            findings.append((rel, lineno, "unguarded-pipe"))

    return findings, invokes_verify


def check_ci_workflows(root: Path, pre_commit: bool, git_ready: bool) -> bool:
    """Verify CI workflow files exist, call scripts/verify.py, and avoid bypasses."""
    try:
        workflows = collect_workflows(root, pre_commit, git_ready)
    except (OSError, RuntimeError) as exc:
        print(f"FAIL: CI workflow scan failed: {exc}")
        return False

    if not workflows:
        print("FAIL: No CI workflow files found in .github/workflows/.")
        return False

    findings: list[tuple[str, int, str]] = []
    any_verify_call = False
    for rel, raw in sorted(workflows.items()):
        text = decode_text_bytes(raw)
        if text is None:
            print(f"FAIL: Binary content in workflow file: {rel}")
            return False
        wf_findings, calls_verify = scan_workflow_content(rel, text)
        findings.extend(wf_findings)
        if calls_verify:
            any_verify_call = True

    if not any_verify_call:
        print("FAIL: No CI workflow invokes scripts/verify.py.")
        return False

    if findings:
        for rel, lineno, rule_name in findings:
            print(f"FAIL: CI bypass pattern ({rule_name}) in {rel}:{lineno}")
        return False

    print(f"PASS: CI workflow scan ({len(workflows)} workflow files)")
    return True


def collect_stack_texts(
    root: Path,
    extensions: frozenset[str],
    pre_commit: bool,
    git_ready: bool,
    skip_verify: bool = True,
) -> dict[str, str]:
    """Read project files for extensions and overlay staged blobs in pre-commit mode."""
    files: dict[str, bytes] = {}
    for path in iter_project_files(root, git_ready=git_ready, skip_verify=skip_verify):
        if path.suffix.lower() not in extensions:
            continue
        rel = path.relative_to(root).as_posix()
        files[rel] = path.read_bytes()

    if pre_commit and git_ready:
        for rel in get_staged_paths(root, "D"):
            files.pop(rel, None)
        for rel in get_staged_paths(root, "ACMR"):
            if skip_verify and rel == VERIFY_REL_PATH:
                continue
            if Path(rel).suffix.lower() in extensions:
                files[rel] = read_staged_blob(root, rel)

    texts: dict[str, str] = {}
    for rel, raw in sorted(files.items()):
        decoded = decode_text_bytes(raw)
        if decoded is None:
            raise ValueError(f"Unexpected binary content in {rel}")
        texts[rel] = decoded
    return texts


def check_skipped_tests(root: Path, stack: str, pre_commit: bool, git_ready: bool) -> bool:
    """Fail if source or test files contain skipped-test markers."""
    pattern = SKIP_TEST_PATTERNS[stack]
    extensions = SKIP_TEST_EXTENSIONS[stack]
    try:
        texts = collect_stack_texts(root, extensions, pre_commit, git_ready, skip_verify=True)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: skip-test scan failed: {exc}")
        return False

    findings: list[tuple[str, int]] = []
    for rel, text in texts.items():
        for lineno, line in enumerate(text.splitlines(), start=1):
            stripped = line.lstrip()
            if stack == "python" and stripped.startswith("#"):
                continue
            if stack in {"ts", "rust"} and stripped.startswith("//"):
                continue
            if pattern.search(line) is not None:
                findings.append((rel, lineno))

    if findings:
        for rel, lineno in findings:
            print(f"FAIL: Skipped test marker in {rel}:{lineno}")
        return False

    print(f"PASS: skip-test scan ({len(texts)} files)")
    return True


def is_python_test_path(rel_path: str) -> bool:
    """Return True if a relative path is a Python test module."""
    name = Path(rel_path).name
    if rel_path == VERIFY_REL_PATH or name in {"__init__.py", "conftest.py"}:
        return False
    if rel_path.startswith("tests/") and name.endswith(".py"):
        return True
    return name.startswith("test_") or name.endswith("_test.py")


def iter_function_body_nodes(func: ast.AST) -> list[ast.AST]:
    """Return AST nodes inside func without descending into nested defs or classes."""
    nodes: list[ast.AST] = []
    stack: list[ast.AST] = list(ast.iter_child_nodes(func))
    while stack:
        current = stack.pop()
        if isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        nodes.append(current)
        stack.extend(ast.iter_child_nodes(current))
    return nodes


def is_assertion_call(call: ast.Call) -> bool:
    """Return True when a call invokes an assertion or exception-expectation helper."""
    target_names = {"raises", "fail", "warns", "deprecated_call"}
    func = call.func
    name = ""
    if isinstance(func, ast.Name):
        name = func.id
    elif isinstance(func, ast.Attribute):
        name = func.attr
    return name in target_names or name.startswith("assert")


def check_python_ast_tests(py_texts: dict[str, str]) -> bool:
    """Verify every Python test function has a real assertion and no tautology."""
    test_files = {rel: txt for rel, txt in py_texts.items() if is_python_test_path(rel)}
    total_tests = 0
    failures: list[str] = []

    for rel, text in sorted(test_files.items()):
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            lineno = exc.lineno or 1
            failures.append(f"{rel}:{lineno}: syntax error: {exc.msg}")
            continue

        for node in ast.walk(tree):
            if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            if not node.name.startswith("test_"):
                continue
            total_tests += 1
            has_real_check = False
            for sub in iter_function_body_nodes(node):
                if isinstance(sub, ast.Assert):
                    if isinstance(sub.test, ast.Constant) and bool(sub.test.value) is True:
                        failures.append(f"{rel}:{sub.lineno}: tautological assert in {node.name}")
                    else:
                        has_real_check = True
                elif isinstance(sub, ast.Call) and is_assertion_call(sub):
                    has_real_check = True
            if not has_real_check:
                failures.append(f"{rel}:{node.lineno}: test {node.name} has no assertion")

    if total_tests == 0:
        failures.append("No Python test_* functions found in test files.")

    if failures:
        for item in failures:
            print(f"FAIL: {item}")
        return False

    print(f"PASS: AST test quality ({total_tests} tests in {len(test_files)} files)")
    return True


def check_python_suppressions(py_texts: dict[str, str]) -> bool:
    """Require a justify comment for noqa, type: ignore, or pragma: no cover."""
    failures: list[str] = []
    for rel, text in sorted(py_texts.items()):
        try:
            tokens = tokenize.generate_tokens(io.StringIO(text).readline)
            for tok in tokens:
                if tok.type != tokenize.COMMENT:
                    continue
                if SUPPRESSION_RE.search(tok.string) and not JUSTIFY_RE.search(tok.string):
                    failures.append(
                        f"{rel}:{tok.start[0]}: suppression comment missing '# justify: <reason>'"
                    )
        except tokenize.TokenError as exc:
            failures.append(f"{rel}: tokenize error: {exc}")

    if failures:
        for item in failures:
            print(f"FAIL: {item}")
        return False

    print(f"PASS: suppression guard ({len(py_texts)} files)")
    return True


def select_non_test_source_paths(py_texts: dict[str, str]) -> dict[str, str]:
    """Select src/ and app/ Python files, or non-test root modules as fallback."""
    scoped = {
        rel: txt
        for rel, txt in py_texts.items()
        if rel.startswith(("src/", "app/")) and not is_python_test_path(rel)
    }
    if scoped:
        return scoped
    return {
        rel: txt
        for rel, txt in py_texts.items()
        if rel != VERIFY_REL_PATH
        and Path(rel).name not in {"setup.py", "conftest.py"}
        and not is_python_test_path(rel)
    }


def is_broad_exception_expr(expr: ast.expr) -> bool:
    """Return True if an AST expression names Exception or BaseException."""
    broad = {"Exception", "BaseException"}
    if isinstance(expr, ast.Name):
        return expr.id in broad
    if isinstance(expr, ast.Attribute):
        return expr.attr in broad
    if isinstance(expr, (ast.Tuple, ast.List)):
        return any(is_broad_exception_expr(item) for item in expr.elts)
    return False


def check_python_suppress_calls(py_texts: dict[str, str]) -> bool:
    """Fail if source files call contextlib.suppress with Exception or BaseException."""
    source_files = select_non_test_source_paths(py_texts)
    failures: list[str] = []

    for rel, text in sorted(source_files.items()):
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError as exc:
            lineno = exc.lineno or 1
            failures.append(f"{rel}:{lineno}: syntax error: {exc.msg}")
            continue

        suppress_names: set[str] = set()
        contextlib_names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name == "contextlib":
                        contextlib_names.add(alias.asname or "contextlib")
            elif isinstance(node, ast.ImportFrom) and node.module == "contextlib":
                for alias in node.names:
                    if alias.name == "suppress":
                        suppress_names.add(alias.asname or "suppress")
                    elif alias.name == "*":
                        suppress_names.add("suppress")

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            matches_suppress = (
                isinstance(node.func, ast.Name) and node.func.id in suppress_names
            ) or (
                isinstance(node.func, ast.Attribute)
                and node.func.attr == "suppress"
                and isinstance(node.func.value, ast.Name)
                and node.func.value.id in contextlib_names
            )
            if matches_suppress and any(is_broad_exception_expr(arg) for arg in node.args):
                failures.append(
                    f"{rel}:{node.lineno}: broad suppress(Exception/BaseException) is forbidden"
                )

    if failures:
        for item in failures:
            print(f"FAIL: {item}")
        return False

    print(f"PASS: exception-suppress guard ({len(source_files)} files)")
    return True


def collect_import_modules(root: Path, py_texts: dict[str, str]) -> list[str]:
    """Build importable module names under src/, app/, or top-level root."""
    src_or_app = [
        rel
        for rel in sorted(py_texts)
        if rel.startswith(("src/", "app/"))
        and not is_python_test_path(rel)
        and Path(rel).name != "__main__.py"
    ]
    modules: list[str] = []
    if src_or_app:
        for rel in src_or_app:
            stripped = rel[4:] if rel.startswith("src/") else rel
            parts = list(Path(stripped).with_suffix("").parts)
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            if parts:
                modules.append(".".join(parts))
        return sorted(dict.fromkeys(modules))

    for rel in sorted(py_texts):
        path = Path(rel)
        if len(path.parts) != 1:
            continue
        if path.name in {"setup.py", "conftest.py", "__main__.py", "__init__.py"}:
            continue
        if is_python_test_path(rel):
            continue
        modules.append(path.stem)
    return sorted(dict.fromkeys(modules))


def run_import_smoke_check(root: Path, py_texts: dict[str, str]) -> bool:
    """Import every project Python module in a clean subprocess."""
    modules = collect_import_modules(root, py_texts)
    env = os.environ.copy()
    path_entries = [str(root / "src"), str(root)]
    existing_pp = env.get("PYTHONPATH", "")
    if existing_pp:
        path_entries.append(existing_pp)
    env["PYTHONPATH"] = os.pathsep.join(path_entries)

    failures: list[str] = []
    for mod_name in modules:
        proc = subprocess.run(
            [
                sys.executable,
                "-c",
                "import importlib, sys; importlib.import_module(sys.argv[1])",
                mod_name,
            ],
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            detail = proc.stderr.strip() or proc.stdout.strip()
            failures.append(f"{mod_name}: {detail}")

    if failures:
        for item in failures:
            print(f"FAIL: import smoke failed for {item}")
        return False

    print(f"PASS: import smoke ({len(modules)} modules)")
    return True


def resolve_python_tool(name: str, allow_path_fallback: bool) -> list[str] | None:
    """Resolve a Python tool using the active interpreter first."""
    if importlib.util.find_spec(name) is not None:
        return [sys.executable, "-m", name]

    exe_dir = Path(sys.executable).parent
    search_dirs = [exe_dir]
    scripts_dir = exe_dir / "Scripts"
    if scripts_dir.is_dir():
        search_dirs.append(scripts_dir)

    candidates = [f"{name}.exe", f"{name}.cmd", name] if os.name == "nt" else [name]
    for directory in search_dirs:
        for candidate in candidates:
            tool_path = directory / candidate
            if tool_path.is_file():
                return [str(tool_path)]

    in_venv = sys.prefix != sys.base_prefix
    if allow_path_fallback or not in_venv:
        which_path = shutil.which(name)
        if which_path is not None:
            return [which_path]
    return None


def resolve_node_tool(root: Path, name: str) -> str | None:
    """Resolve a Node tool from local node_modules/.bin before PATH."""
    bin_dir = root / "node_modules" / ".bin"
    candidates = [f"{name}.cmd", name] if os.name == "nt" else [name]
    for candidate in candidates:
        local_bin = bin_dir / candidate
        if local_bin.is_file():
            return str(local_bin)
    return shutil.which(name)


def handle_missing_tool(tool_name: str, allow_missing: bool) -> bool:
    """Print a warning or fail loudly when a required tool is absent."""
    if allow_missing:
        print(f"WARN: Missing tool skipped (--allow-missing-tools): {tool_name}")
        return True
    print(f"FAIL: Required tool missing: {tool_name}")
    return False


def run_checked_step(label: str, cmd: list[str], cwd: Path) -> bool:
    """Run a command and fail if the exit code is non-zero."""
    proc = run_cmd(cmd, cwd)
    if proc.returncode != 0:
        print_process_output(proc)
        print(f"FAIL: {label} (exit {proc.returncode})")
        return False
    print(f"PASS: {label}")
    return True


def run_python_syntax_check(py_texts: dict[str, str]) -> bool:
    """Parse all Python files with ast.parse."""
    failures: list[str] = []
    for rel, source in sorted(py_texts.items()):
        try:
            ast.parse(source, filename=rel)
        except SyntaxError as exc:
            lineno = exc.lineno or 1
            failures.append(f"{rel}:{lineno}: {exc.msg}")

    if failures:
        for item in failures:
            print(f"FAIL: Python syntax error in {item}")
        return False
    print(f"PASS: Python syntax check ({len(py_texts)} files)")
    return True


def extract_pytest_summary(output: str) -> str:
    """Extract a concise test summary string from pytest output."""
    match = re.search(r"(\d+\s+passed[^\n]*)", output)
    if match is not None:
        return match.group(1).strip()
    return "passed"


def run_pytest_step(label: str, cmd: list[str], cwd: Path) -> bool:
    """Run a pytest-based command and reject zero collected tests."""
    proc = run_cmd(cmd, cwd)
    combined = f"{proc.stdout}\n{proc.stderr}"
    if proc.returncode == 5:
        print_process_output(proc)
        print("FAIL: Zero tests collected (pytest exit code 5).")
        return False
    if re.search(r"\bno tests ran\b", combined, re.IGNORECASE) is not None:
        print_process_output(proc)
        print("FAIL: Zero tests collected (no tests ran).")
        return False
    if proc.returncode != 0:
        print_process_output(proc)
        print(f"FAIL: {label} (exit {proc.returncode})")
        return False
    summary = extract_pytest_summary(combined)
    print(f"PASS: {label} ({summary})")
    return True


def verify_python(
    root: Path,
    cfg: GateConfig,
    pre_commit: bool,
    allow_missing: bool,
    git_ready: bool,
) -> list[tuple[bool, str]]:
    """Run Python checks for the active mode and tier."""
    results: list[tuple[bool, str]] = []
    try:
        py_texts = collect_stack_texts(
            root, frozenset({".py"}), pre_commit, git_ready, skip_verify=False
        )
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"FAIL: Collecting Python files failed: {exc}")
        return [(False, "collect python files")]

    results.append((run_python_syntax_check(py_texts), "python syntax"))

    ruff_cmd = resolve_python_tool("ruff", allow_path_fallback=True)
    if cfg.tier in {"standard", "full"}:
        if ruff_cmd is None:
            results.append((handle_missing_tool("ruff", allow_missing), "ruff format --check"))
        else:
            ok_fmt = run_checked_step(
                "ruff format --check", [*ruff_cmd, "format", "--check", "."], root
            )
            results.append((ok_fmt, "ruff format --check"))

    if ruff_cmd is None:
        results.append((handle_missing_tool("ruff", allow_missing), "ruff check"))
    else:
        results.append(
            (run_checked_step("ruff check", [*ruff_cmd, "check", "."], root), "ruff check")
        )

    if cfg.tier == "basic":
        return results

    results.append((check_python_ast_tests(py_texts), "AST test quality"))
    results.append((check_python_suppressions(py_texts), "suppression guard"))
    results.append((check_python_suppress_calls(py_texts), "exception-suppress guard"))

    if pre_commit:
        return results

    results.append((run_import_smoke_check(root, py_texts), "import smoke"))

    mypy_cmd = resolve_python_tool("mypy", allow_path_fallback=False)
    if mypy_cmd is None:
        results.append((handle_missing_tool("mypy", allow_missing), "mypy"))
    else:
        ok_mypy = run_checked_step(
            "mypy", [*mypy_cmd, "--python-executable", sys.executable, "."], root
        )
        results.append((ok_mypy, "mypy"))

    pytest_cmd = resolve_python_tool("pytest", allow_path_fallback=False)
    if cfg.tier == "standard":
        if pytest_cmd is None:
            results.append((handle_missing_tool("pytest", allow_missing), "pytest"))
        else:
            results.append((run_pytest_step("pytest", pytest_cmd, root), "pytest"))
        return results

    if pytest_cmd is None:
        results.append((handle_missing_tool("pytest", allow_missing), "pytest coverage"))
        return results

    src_has_py = any(rel.startswith("src/") for rel in py_texts)
    cov_target = "src" if src_has_py else "."
    if importlib.util.find_spec("pytest_cov") is not None:
        cov_cmd = [
            *pytest_cmd,
            f"--cov={cov_target}",
            "--cov-report=term-missing",
            f"--cov-fail-under={cfg.coverage_floor:g}",
        ]
        cov_label = f"pytest coverage >= {cfg.coverage_floor:g}%"
        results.append((run_pytest_step(cov_label, cov_cmd, root), cov_label))
        return results

    coverage_cmd = resolve_python_tool("coverage", allow_path_fallback=False)
    if coverage_cmd is not None:
        cov_run_cmd = [*coverage_cmd, "run", "-m", "pytest"]
        ok_run = run_pytest_step("coverage run pytest", cov_run_cmd, root)
        results.append((ok_run, "coverage run pytest"))
        if ok_run:
            rep_label = f"coverage report >= {cfg.coverage_floor:g}%"
            ok_rep = run_checked_step(
                rep_label,
                [*coverage_cmd, "report", f"--fail-under={cfg.coverage_floor:g}"],
                root,
            )
            results.append((ok_rep, rep_label))
        return results

    results.append((handle_missing_tool("pytest-cov/coverage", allow_missing), "pytest-cov"))
    return results


def run_node_test_step(
    node_cmd: str,
    cwd: Path,
    coverage_floor: float | None,
) -> bool:
    """Run node --test and verify test count > 0 and optional coverage floor."""
    cmd = [node_cmd, "--test"]
    if coverage_floor is not None:
        cmd.append("--experimental-test-coverage")
    proc = run_cmd(cmd, cwd)
    combined = f"{proc.stdout}\n{proc.stderr}"
    if proc.returncode != 0:
        print_process_output(proc)
        print(f"FAIL: node --test (exit {proc.returncode})")
        return False

    summary_matches = list(re.finditer(r"(?im)^(?:\s*(?:\u2139|#)\s*)?tests\s+(\d+)\s*$", combined))
    if summary_matches:
        test_count = int(summary_matches[-1].group(1))
    else:
        tap_matches = list(re.finditer(r"(?m)^1\.\.(\d+)\s*$", combined))
        test_count = int(tap_matches[-1].group(1)) if tap_matches else 0
    if test_count == 0:
        print_process_output(proc)
        print("FAIL: Zero or uncounted tests executed in node --test output.")
        return False
    if coverage_floor is not None:
        match = re.search(r"(?im)all files\s*\|\s*([0-9]+(?:\.[0-9]+)?)", combined)
        if match is None:
            print_process_output(proc)
            print("FAIL: Could not parse coverage from node --test output.")
            return False
        pct = float(match.group(1))
        if pct < coverage_floor:
            print_process_output(proc)
            print(f"FAIL: Coverage {pct:.2f}% is below floor {coverage_floor:g}%.")
            return False
        print(f"PASS: node --test ({test_count} tests, coverage {pct:.2f}% >= {coverage_floor:g}%)")
        return True

    print(f"PASS: node --test ({test_count} tests)")
    return True


TS_SUPPRESS_RE = re.compile(r"(?i)(?:eslint-disable|@ts-ignore\b|@ts-nocheck\b|@ts-expect-error\b)")
TS_TLS_BYPASS_RE = re.compile(
    r"(?i)(?:rejectUnauthorized\s*:\s*false\b|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*['\"]?0\b)"
)
RUST_SUPPRESS_RE = re.compile(r"#!?\[allow\(")
RUST_TLS_BYPASS_RE = re.compile(r"danger_accept_invalid_certs\s*\(\s*true\s*\)")
JUSTIFY_REASON_RE = re.compile(r"(?i)justify:\s*\S")


def check_ts_rust_safety(root: Path, stack: str, pre_commit: bool, git_ready: bool) -> bool:
    """Block unjustified suppressions and TLS-disable bypasses in TS and Rust files."""
    exts = {".ts", ".tsx", ".js", ".mjs", ".cjs"} if stack == "ts" else {".rs"}
    sup_re = TS_SUPPRESS_RE if stack == "ts" else RUST_SUPPRESS_RE
    tls_re = TS_TLS_BYPASS_RE if stack == "ts" else RUST_TLS_BYPASS_RE
    files = [
        path
        for path in iter_project_files(root, git_ready=git_ready, skip_verify=True)
        if path.suffix.lower() in exts
    ]
    violations: list[str] = []
    for path in files:
        rel = path.relative_to(root).as_posix()
        text = _read_ui_text(root, rel, pre_commit, git_ready)
        if text is None:
            continue
        for idx, line in enumerate(text.splitlines(), start=1):
            if tls_re.search(line):
                violations.append(f"{rel}:{idx}: TLS verification disabled (forbidden)")
            if sup_re.search(line) and not JUSTIFY_REASON_RE.search(line):
                violations.append(f"{rel}:{idx}: suppression missing 'justify: <reason>' comment")
    if violations:
        for item in violations:
            print(f"FAIL: safety-guard: {item}")
        return False
    print(f"PASS: safety-guard ({len(files)} {stack} files checked)")
    return True


def verify_ts(
    root: Path,
    cfg: GateConfig,
    pre_commit: bool,
    allow_missing: bool,
    git_ready: bool,
) -> list[tuple[bool, str]]:
    """Run TypeScript and JavaScript checks for the active mode and tier."""
    results: list[tuple[bool, str]] = []
    node_cmd = shutil.which("node")
    js_files = [
        path
        for path in iter_project_files(root, git_ready=git_ready, skip_verify=True)
        if path.suffix.lower() in {".js", ".mjs", ".cjs"}
    ]
    if js_files:
        if node_cmd is None:
            results.append((handle_missing_tool("node", allow_missing), "node --check"))
        else:
            all_js_ok = True
            for js_path in js_files:
                rel = js_path.relative_to(root).as_posix()
                if not run_checked_step(f"node --check {rel}", [node_cmd, "--check", rel], root):
                    all_js_ok = False
            results.append((all_js_ok, f"node --check ({len(js_files)} files)"))

    eslint_cmd = resolve_node_tool(root, "eslint")
    if eslint_cmd is None:
        results.append((handle_missing_tool("eslint", allow_missing), "eslint"))
    else:
        results.append((run_checked_step("eslint", [eslint_cmd, "."], root), "eslint"))

    if cfg.tier == "basic" or pre_commit:
        return results

    results.append((check_ts_rust_safety(root, "ts", pre_commit, git_ready), "TS safety guard"))

    tsc_cmd = resolve_node_tool(root, "tsc")
    if tsc_cmd is None:
        results.append((handle_missing_tool("tsc", allow_missing), "tsc --noEmit"))
    else:
        results.append(
            (run_checked_step("tsc --noEmit", [tsc_cmd, "--noEmit"], root), "tsc --noEmit")
        )

    if node_cmd is None:
        results.append((handle_missing_tool("node", allow_missing), "node --test"))
        return results

    floor = cfg.coverage_floor if cfg.tier == "full" else None
    results.append((run_node_test_step(node_cmd, root, coverage_floor=floor), "node --test"))
    return results


def run_cargo_test_step(cargo_cmd: str, cwd: Path) -> bool:
    """Run cargo test and verify at least one test passed."""
    proc = run_cmd([cargo_cmd, "test"], cwd)
    combined = f"{proc.stdout}\n{proc.stderr}"
    if proc.returncode != 0:
        print_process_output(proc)
        print(f"FAIL: cargo test (exit {proc.returncode})")
        return False
    passed_regex = r"test result: ok\.\s+(\d+)\s+passed;"
    counts = [int(n) for n in re.findall(passed_regex, combined)]
    if sum(counts) == 0:
        print_process_output(proc)
        print("FAIL: Zero Rust tests ran or passed.")
        return False
    print(f"PASS: cargo test ({sum(counts)} passed)")
    return True


def has_cargo_llvm_cov(cargo_cmd: str, cwd: Path) -> bool:
    """Return True if cargo-llvm-cov is available."""
    if shutil.which("cargo-llvm-cov") is not None:
        return True
    proc = run_cmd([cargo_cmd, "llvm-cov", "--version"], cwd)
    return proc.returncode == 0


def verify_rust(
    root: Path,
    cfg: GateConfig,
    pre_commit: bool,
    allow_missing: bool,
    git_ready: bool = False,
) -> list[tuple[bool, str]]:
    """Run Rust checks for the active mode and tier."""
    results: list[tuple[bool, str]] = []
    if cfg.tier != "basic" and not pre_commit:
        results.append(
            (check_ts_rust_safety(root, "rust", pre_commit, git_ready), "Rust safety guard")
        )
    cargo_cmd = shutil.which("cargo")
    if cargo_cmd is None:
        return [(handle_missing_tool("cargo", allow_missing), "cargo")]

    if cfg.tier == "full" and not pre_commit:
        ok_fmt = run_checked_step("cargo fmt --check", [cargo_cmd, "fmt", "--", "--check"], root)
        results.append((ok_fmt, "cargo fmt --check"))

    ok_clippy = run_checked_step(
        "cargo clippy",
        [cargo_cmd, "clippy", "--all-targets", "--", "-D", "warnings"],
        root,
    )
    results.append((ok_clippy, "cargo clippy"))

    if cfg.tier == "basic" or pre_commit:
        return results

    results.append((run_cargo_test_step(cargo_cmd, root), "cargo test"))

    if cfg.tier == "standard":
        return results

    if not has_cargo_llvm_cov(cargo_cmd, root):
        results.append((handle_missing_tool("cargo-llvm-cov", allow_missing), "cargo-llvm-cov"))
        return results

    cov_label = f"cargo llvm-cov >= {cfg.coverage_floor:g}%"
    ok_cov = run_checked_step(
        cov_label,
        [cargo_cmd, "llvm-cov", "--fail-under-lines", f"{cfg.coverage_floor:g}"],
        root,
    )
    results.append((ok_cov, cov_label))
    return results


def git_show_ref_text(root: Path, git_cmd: str, base_ref: str, rel_path: str) -> str | None:
    """Read a file from base_ref, or return None if absent in base_ref."""
    proc = subprocess.run(
        [git_cmd, "show", f"{base_ref}:{rel_path}"],
        cwd=root,
        capture_output=True,
    )
    if proc.returncode != 0:
        return None
    return proc.stdout.decode("utf-8", errors="replace")


PROTECTED_CONFIG_FILES = frozenset(
    {
        "pyproject.toml",
        "tsconfig.json",
        "eslint.config.mjs",
        "package.json",
        "Cargo.toml",
        "clippy.toml",
    }
)


def strip_toml_comment_and_update_depth(line: str, depth: int) -> tuple[str, int]:
    """Strip unquoted TOML comments from line and return updated bracket depth."""
    in_single = False
    in_double = False
    escaped = False
    out: list[str] = []
    for ch in line:
        if escaped:
            out.append(ch)
            escaped = False
            continue
        if in_double:
            out.append(ch)
            if ch == "\\":
                escaped = True
            elif ch == '"':
                in_double = False
            continue
        if in_single:
            out.append(ch)
            if ch == "'":
                in_single = False
            continue
        if ch == "#":
            break
        if ch == '"':
            in_double = True
        elif ch == "'":
            in_single = True
        elif ch == "[":
            depth += 1
        elif ch == "]":
            depth = max(0, depth - 1)
        out.append(ch)
    return "".join(out), depth


def split_toml_sections(toml_text: str) -> list[tuple[str, list[str]]]:
    """Split TOML text into (section_name, cleaned_lines) pairs."""
    sections: list[tuple[str, list[str]]] = [("", [])]
    depth = 0
    for raw_line in toml_text.splitlines():
        cleaned, next_depth = strip_toml_comment_and_update_depth(raw_line, depth)
        stripped = cleaned.strip()
        if depth == 0 and stripped.startswith("[") and stripped.endswith("]"):
            if stripped.startswith("[[") and stripped.endswith("]]"):
                sections.append((stripped, []))
            else:
                sections.append((stripped[1:-1].strip(), []))
            depth = next_depth
            continue
        sections[-1][1].append(cleaned)
        depth = next_depth
    return sections


def get_toml_section_lines(toml_text: str, section_name: str) -> list[str]:
    """Return all cleaned lines belonging to the named TOML section."""
    lines: list[str] = []
    for name, sec_lines in split_toml_sections(toml_text):
        if name == section_name:
            lines.extend(sec_lines)
    return lines


def parse_toml_section_key_values(section_lines: list[str], target_key: str) -> set[str]:
    """Extract quoted string values for target_key (string or multi-line array)."""
    values: set[str] = set()
    key_re = re.compile(rf"^\s*{re.escape(target_key)}\s*=\s*(.*)$")
    depth = 0
    collecting = False
    buf: list[str] = []
    for line in section_lines:
        if not collecting:
            if depth == 0:
                match = key_re.match(line)
                if match is not None:
                    rhs = match.group(1)
                    _, rhs_depth = strip_toml_comment_and_update_depth(rhs, 0)
                    if rhs_depth == 0:
                        values.update(re.findall(r"""["']([^"']+)["']""", rhs))
                    else:
                        collecting = True
                        buf = [rhs]
                        depth = rhs_depth
                    continue
            _, depth = strip_toml_comment_and_update_depth(line, depth)
        else:
            buf.append(line)
            _, depth = strip_toml_comment_and_update_depth(line, depth)
            if depth == 0:
                combined = "\n".join(buf)
                values.update(re.findall(r"""["']([^"']+)["']""", combined))
                collecting = False
                buf = []
    return values


def parse_toml_kv_map(section_lines: list[str]) -> dict[str, str]:
    """Extract top-level key = value assignments from TOML section lines."""
    kv: dict[str, str] = {}
    depth = 0
    collecting_key: str | None = None
    buf: list[str] = []
    assign_re = re.compile(r"^\s*([A-Za-z0-9_.-]+)\s*=\s*(.*)$")
    for line in section_lines:
        if collecting_key is None:
            if depth == 0:
                match = assign_re.match(line)
                if match is not None:
                    key = match.group(1)
                    rhs = match.group(2)
                    _, rhs_depth = strip_toml_comment_and_update_depth(rhs, 0)
                    if rhs_depth == 0:
                        kv[key] = rhs.strip()
                    else:
                        collecting_key = key
                        buf = [rhs]
                        depth = rhs_depth
                    continue
            _, depth = strip_toml_comment_and_update_depth(line, depth)
        else:
            buf.append(line)
            _, depth = strip_toml_comment_and_update_depth(line, depth)
            if depth == 0:
                kv[collecting_key] = " ".join(part.strip() for part in buf)
                collecting_key = None
                buf = []
    return kv


def parse_ruff_select_codes(toml_text: str) -> set[str]:
    """Extract rule codes from [tool.ruff.lint] select = [...] in pyproject.toml."""
    lines = get_toml_section_lines(toml_text, "tool.ruff.lint")
    return parse_toml_section_key_values(lines, "select")


def parse_per_file_ignores(toml_text: str) -> dict[str, set[str]]:
    """Extract [tool.ruff.lint.per-file-ignores] mapping from pyproject.toml."""
    lines = get_toml_section_lines(toml_text, "tool.ruff.lint.per-file-ignores")
    ignores: dict[str, set[str]] = {}
    item_re = re.compile(r"""^\s*["']([^"']+)["']\s*=\s*(.*)$""")
    current_pat: str | None = None
    buf: list[str] = []
    depth = 0
    for line in lines:
        if current_pat is None:
            match = item_re.match(line)
            if match is None:
                continue
            pat = match.group(1)
            rhs = match.group(2)
            _, rhs_depth = strip_toml_comment_and_update_depth(rhs, 0)
            if rhs_depth == 0:
                ignores[pat] = set(re.findall(r"""["']([A-Za-z0-9]+)["']""", rhs))
            else:
                current_pat = pat
                buf = [rhs]
                depth = rhs_depth
        else:
            buf.append(line)
            _, depth = strip_toml_comment_and_update_depth(line, depth)
            if depth == 0:
                combined = "\n".join(buf)
                ignores[current_pat] = set(re.findall(r"""["']([A-Za-z0-9]+)["']""", combined))
                current_pat = None
                buf = []
    return ignores


def check_gate_tier_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect tier, floor, schema, stack, sha256, or history weakening in .gate-tier.json."""
    if not new_path.is_file():
        violations.append(".gate-tier.json was deleted.")
        return
    try:
        new_data = json.loads(new_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        violations.append(f".gate-tier.json is invalid: {exc}")
        return
    if old_text is None:
        return
    try:
        old_data = json.loads(old_text)
    except json.JSONDecodeError:
        return
    if not isinstance(old_data, dict) or not isinstance(new_data, dict):
        return

    old_tier = old_data.get("tier")
    new_tier = new_data.get("tier")
    if (
        isinstance(old_tier, str)
        and isinstance(new_tier, str)
        and old_tier in TIER_RANK
        and new_tier in TIER_RANK
        and TIER_RANK[new_tier] < TIER_RANK[old_tier]
    ):
        violations.append(f".gate-tier.json lowered tier from {old_tier} to {new_tier}.")

    old_floor = old_data.get("coverage_floor")
    new_floor = new_data.get("coverage_floor")
    if (
        isinstance(old_floor, (int, float))
        and not isinstance(old_floor, bool)
        and isinstance(new_floor, (int, float))
        and not isinstance(new_floor, bool)
        and float(new_floor) < float(old_floor)
    ):
        violations.append(
            f".gate-tier.json lowered coverage_floor from {old_floor} to {new_floor}."
        )

    old_stack = old_data.get("stack")
    new_stack = new_data.get("stack")
    if isinstance(old_stack, str) and new_stack != old_stack:
        violations.append(f".gate-tier.json changed stack from {old_stack!r} to {new_stack!r}.")

    old_schema = old_data.get("schema_version")
    new_schema = new_data.get("schema_version")
    if (
        isinstance(old_schema, int)
        and not isinstance(old_schema, bool)
        and (
            isinstance(new_schema, bool)
            or not isinstance(new_schema, int)
            or new_schema < old_schema
        )
    ):
        violations.append(
            f".gate-tier.json downgraded schema_version from {old_schema} to {new_schema!r}."
        )

    if "verify_sha256" in old_data:
        if "verify_sha256" not in new_data:
            violations.append(".gate-tier.json removed verify_sha256.")
        elif new_data.get("verify_sha256") != old_data.get("verify_sha256"):
            violations.append(".gate-tier.json modified verify_sha256.")

    old_hist = old_data.get("history")
    new_hist = new_data.get("history")
    if isinstance(old_hist, list) and isinstance(new_hist, list) and len(new_hist) < len(old_hist):
        violations.append(".gate-tier.json shrank history.")

    if old_data.get("ui") is True and new_data.get("ui") is not True:
        violations.append(".gate-tier.json disabled ui design gate.")


def is_src_omit_entry(entry: str) -> bool:
    """Return True if a coverage omit pattern targets the src directory."""
    norm = entry.strip().replace("\\", "/").lstrip("./")
    return norm == "src" or norm.startswith(("src/", "src*")) or "/src" in norm


def count_non_test_untyped_overrides(toml_text: str) -> int:
    """Count mypy disallow_untyped_defs = false settings outside tests.* overrides."""
    count = 0
    for sec_name, sec_lines in split_toml_sections(toml_text):
        if sec_name not in {"tool.mypy", "[[tool.mypy.overrides]]"}:
            continue
        sec_text = "\n".join(sec_lines)
        if re.search(r"(?m)^\s*disallow_untyped_defs\s*=\s*false\b", sec_text) is None:
            continue
        if sec_name == "tool.mypy":
            count += 1
            continue
        modules = parse_toml_section_key_values(sec_lines, "module")
        if modules != {"tests.*"}:
            count += 1
    return count


def check_pyproject_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect lint, type, or coverage weakening in pyproject.toml."""
    if not new_path.is_file():
        if old_text is not None:
            violations.append("pyproject.toml was deleted.")
        return
    new_text = new_path.read_text(encoding="utf-8", errors="replace")

    if old_text is not None:
        old_mypy = "\n".join(get_toml_section_lines(old_text, "tool.mypy"))
        new_mypy = "\n".join(get_toml_section_lines(new_text, "tool.mypy"))
        had_strict = re.search(r"(?m)^\s*strict\s*=\s*true\b", old_mypy) is not None
        has_strict = re.search(r"(?m)^\s*strict\s*=\s*true\b", new_mypy) is not None
        if had_strict and not has_strict:
            violations.append("pyproject.toml removed mypy strict = true.")

        old_rules = parse_ruff_select_codes(old_text)
        new_rules = parse_ruff_select_codes(new_text)
        removed_rules = sorted(old_rules - new_rules)
        if removed_rules:
            violations.append(f"pyproject.toml removed ruff rules: {', '.join(removed_rules)}.")

        for ruff_key in ("ignore", "extend-ignore"):
            old_ruff_ignore = parse_toml_section_key_values(
                get_toml_section_lines(old_text, "tool.ruff.lint"), ruff_key
            )
            new_ruff_ignore = parse_toml_section_key_values(
                get_toml_section_lines(new_text, "tool.ruff.lint"), ruff_key
            )
            added_ruff_ignore = sorted(new_ruff_ignore - old_ruff_ignore)
            if added_ruff_ignore:
                violations.append(
                    f"pyproject.toml added [tool.ruff.lint] {ruff_key} rules: "
                    f"{', '.join(added_ruff_ignore)}."
                )

        for excl_key in ("exclude", "extend-exclude"):
            old_ruff_exclude = parse_toml_section_key_values(
                get_toml_section_lines(old_text, "tool.ruff"), excl_key
            )
            new_ruff_exclude = parse_toml_section_key_values(
                get_toml_section_lines(new_text, "tool.ruff"), excl_key
            )
            added_ruff_exclude = sorted(new_ruff_exclude - old_ruff_exclude)
            if added_ruff_exclude:
                violations.append(
                    f"pyproject.toml added [tool.ruff] {excl_key} entries: "
                    f"{', '.join(added_ruff_exclude)}."
                )

        old_mypy_exclude = parse_toml_section_key_values(
            get_toml_section_lines(old_text, "tool.mypy"), "exclude"
        )
        new_mypy_exclude = parse_toml_section_key_values(
            get_toml_section_lines(new_text, "tool.mypy"), "exclude"
        )
        added_mypy_exclude = sorted(new_mypy_exclude - old_mypy_exclude)
        if added_mypy_exclude:
            violations.append(
                f"pyproject.toml added [tool.mypy] exclude entries: {', '.join(added_mypy_exclude)}."
            )

        old_ignores = parse_per_file_ignores(old_text)
        new_ignores = parse_per_file_ignores(new_text)
        for pattern, codes in sorted(new_ignores.items()):
            if pattern not in old_ignores:
                violations.append(f"pyproject.toml added per-file-ignores for {pattern}.")
            else:
                added_codes = sorted(codes - old_ignores[pattern])
                if added_codes:
                    violations.append(
                        f"pyproject.toml added per-file-ignores {added_codes} for {pattern}."
                    )

        old_ignore_err = len(re.findall(r"(?m)^\s*ignore_errors\s*=\s*true\b", old_text))
        new_ignore_err = len(re.findall(r"(?m)^\s*ignore_errors\s*=\s*true\b", new_text))
        if new_ignore_err > old_ignore_err:
            violations.append("pyproject.toml added ignore_errors = true.")

        non_test_untyped_old = count_non_test_untyped_overrides(old_text)
        non_test_untyped_new = count_non_test_untyped_overrides(new_text)
        if non_test_untyped_new > non_test_untyped_old:
            violations.append("pyproject.toml added disallow_untyped_defs = false outside tests.*.")

        old_cov_omit = {
            item
            for item in parse_toml_section_key_values(
                get_toml_section_lines(old_text, "tool.coverage.run"), "omit"
            )
            if is_src_omit_entry(item)
        }
        new_cov_omit = {
            item
            for item in parse_toml_section_key_values(
                get_toml_section_lines(new_text, "tool.coverage.run"), "omit"
            )
            if is_src_omit_entry(item)
        }
        added_src_omits = sorted(new_cov_omit - old_cov_omit)
        if added_src_omits:
            violations.append(
                f"pyproject.toml added [tool.coverage.run] omit for src: {', '.join(added_src_omits)}."
            )


def check_tsconfig_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect compiler strictness weakening in tsconfig.json."""
    if not new_path.is_file():
        if old_text is not None:
            violations.append("tsconfig.json was deleted.")
        return
    try:
        new_data = json.loads(new_path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError) as exc:
        violations.append(f"tsconfig.json is invalid JSON: {exc}")
        return
    if old_text is None:
        return
    try:
        old_data = json.loads(old_text)
    except json.JSONDecodeError:
        return
    if not isinstance(old_data, dict) or not isinstance(new_data, dict):
        return

    old_opts = old_data.get("compilerOptions")
    new_opts = new_data.get("compilerOptions")
    if isinstance(old_opts, dict):
        if not isinstance(new_opts, dict):
            violations.append("tsconfig.json removed compilerOptions.")
        else:
            strict_keys = (
                "strict",
                "noUncheckedIndexedAccess",
                "noImplicitReturns",
                "noEmit",
                "strictNullChecks",
                "noImplicitAny",
            )
            for key in strict_keys:
                if old_opts.get(key) is True and new_opts.get(key) is not True:
                    violations.append(f"tsconfig.json weakened or removed compilerOptions.{key}.")

    old_excl_raw = old_data.get("exclude")
    new_excl_raw = new_data.get("exclude")
    old_excl = (
        {item for item in old_excl_raw if isinstance(item, str)}
        if isinstance(old_excl_raw, list)
        else set()
    )
    new_excl = (
        {item for item in new_excl_raw if isinstance(item, str)}
        if isinstance(new_excl_raw, list)
        else set()
    )
    added_excl = sorted(new_excl - old_excl)
    if added_excl:
        violations.append(f"tsconfig.json added exclude entries: {', '.join(added_excl)}.")

    old_incl_raw = old_data.get("include")
    new_incl_raw = new_data.get("include")
    old_incl = (
        {item for item in old_incl_raw if isinstance(item, str)}
        if isinstance(old_incl_raw, list)
        else set()
    )
    new_incl = (
        {item for item in new_incl_raw if isinstance(item, str)}
        if isinstance(new_incl_raw, list)
        else set()
    )
    for req in ("src", "tests"):
        if req in old_incl and req not in new_incl:
            violations.append(f"tsconfig.json removed {req!r} from include.")


def check_eslint_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect disabled rules or removed presets in eslint.config.mjs."""
    if not new_path.is_file():
        if old_text is not None:
            violations.append("eslint.config.mjs was deleted.")
        return
    new_text = new_path.read_text(encoding="utf-8", errors="replace")
    if old_text is None:
        return

    for preset in ("js.configs.recommended", "tseslint.configs.recommended"):
        if preset in old_text and preset not in new_text:
            violations.append(f"eslint.config.mjs removed {preset}.")

    off_pat = re.compile(r"""(?i):\s*(?:\[\s*)?(?:["']off["']|0(?=\s*[,\]\}]))""")
    if re.search(r"""(?i)["']?rules["']?\s*:""", new_text) is not None:
        old_offs = len(off_pat.findall(old_text))
        new_offs = len(off_pat.findall(new_text))
        if new_offs > old_offs:
            violations.append("eslint.config.mjs added disabled rule ('off' or 0) in rules.")

    ignore_target_pat = re.compile(
        r"""["'](?:src(?:/\*\*)?|tests(?:/\*\*)?|\*\*/\*\.[cm]?[jt]s)["']"""
    )
    if len(ignore_target_pat.findall(new_text)) > len(ignore_target_pat.findall(old_text)):
        violations.append("eslint.config.mjs added source/test patterns to ignores.")


def check_package_json_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect weakened scripts or removed verify script in package.json."""
    if not new_path.is_file():
        if old_text is not None:
            violations.append("package.json was deleted.")
        return
    try:
        new_data = json.loads(new_path.read_text(encoding="utf-8", errors="replace"))
    except (OSError, json.JSONDecodeError) as exc:
        violations.append(f"package.json is invalid JSON: {exc}")
        return
    if old_text is None:
        return
    try:
        old_data = json.loads(old_text)
    except json.JSONDecodeError:
        return
    if not isinstance(old_data, dict) or not isinstance(new_data, dict):
        return

    old_scripts = old_data.get("scripts")
    new_scripts = new_data.get("scripts")
    if isinstance(old_scripts, dict) and isinstance(old_scripts.get("verify"), str):
        new_verify = new_scripts.get("verify") if isinstance(new_scripts, dict) else None
        if not isinstance(new_verify, str) or VERIFY_CALL_RE.search(new_verify) is None:
            violations.append("package.json removed or weakened scripts.verify.")

    if isinstance(new_scripts, dict):
        for sname, scmd in sorted(new_scripts.items()):
            if not isinstance(scmd, str):
                continue
            old_cmd = old_scripts.get(sname) if isinstance(old_scripts, dict) else None
            for rule_name, pat in CI_FORBIDDEN_RULES:
                if rule_name in {"continue-on-error", "if-always"}:
                    continue
                if pat.search(scmd) is not None and (
                    not isinstance(old_cmd, str) or pat.search(old_cmd) is None
                ):
                    violations.append(f"package.json script {sname!r} added bypass ({rule_name}).")


def check_cargo_toml_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect clippy or rust lint weakening in Cargo.toml."""
    if not new_path.is_file():
        if old_text is not None:
            violations.append("Cargo.toml was deleted.")
        return
    new_text = new_path.read_text(encoding="utf-8", errors="replace")
    if old_text is None:
        return

    for sec_name in ("lints.clippy", "workspace.lints.clippy"):
        old_kv = parse_toml_kv_map(get_toml_section_lines(old_text, sec_name))
        new_kv = parse_toml_kv_map(get_toml_section_lines(new_text, sec_name))
        for req_key in ("all", "unwrap_used", "expect_used"):
            if req_key in old_kv and "deny" in old_kv[req_key]:
                new_val = new_kv.get(req_key, "")
                if "deny" not in new_val:
                    violations.append(
                        f"Cargo.toml removed or weakened [{sec_name}] {req_key} = deny."
                    )
        for key, new_val in sorted(new_kv.items()):
            if re.search(r"""["']allow["']""", new_val) is not None:
                old_val = old_kv.get(key, "")
                if re.search(r"""["']allow["']""", old_val) is None:
                    violations.append(f"Cargo.toml added allow lint in [{sec_name}]: {key}.")

    for sec_name in ("lints.rust", "workspace.lints.rust"):
        old_kv = parse_toml_kv_map(get_toml_section_lines(old_text, sec_name))
        new_kv = parse_toml_kv_map(get_toml_section_lines(new_text, sec_name))
        for key, new_val in sorted(new_kv.items()):
            if re.search(r"""["']allow["']""", new_val) is not None:
                old_val = old_kv.get(key, "")
                if re.search(r"""["']allow["']""", old_val) is None:
                    violations.append(f"Cargo.toml added allow lint in [{sec_name}]: {key}.")


def check_clippy_toml_diff(violations: list[str], old_text: str | None, new_path: Path) -> None:
    """Detect added allow settings or removed disallow rules in clippy.toml."""
    if not new_path.is_file():
        if old_text is not None:
            violations.append("clippy.toml was deleted.")
        return
    new_text = new_path.read_text(encoding="utf-8", errors="replace")
    if old_text is None:
        return

    old_kv = parse_toml_kv_map(get_toml_section_lines(old_text, ""))
    new_kv = parse_toml_kv_map(get_toml_section_lines(new_text, ""))
    for key, new_val in sorted(new_kv.items()):
        if "allow" in key.lower():
            old_val = old_kv.get(key)
            if old_val is None or (
                old_val.strip().lower() == "false" and new_val.strip().lower() == "true"
            ):
                violations.append(f"clippy.toml added or enabled {key}.")
    for key in sorted(old_kv):
        if key.startswith("disallowed-") and key not in new_kv:
            violations.append(f"clippy.toml removed {key}.")


def inspect_protected_path(
    root: Path,
    git_cmd: str,
    base_ref: str,
    status: str,
    rel: str,
    violations: list[str],
) -> None:
    """Run the appropriate weakening check for one protected relative path."""
    if rel == VERIFY_REL_PATH:
        violations.append(f"Protected file {VERIFY_REL_PATH} was modified.")
        return
    if rel == ".gate-tier.json":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_gate_tier_diff(violations, old_text, root / rel)
        return
    if rel == "pyproject.toml":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_pyproject_diff(violations, old_text, root / rel)
        return
    if rel == "tsconfig.json":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_tsconfig_diff(violations, old_text, root / rel)
        return
    if rel == "eslint.config.mjs":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_eslint_diff(violations, old_text, root / rel)
        return
    if rel == "package.json":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_package_json_diff(violations, old_text, root / rel)
        return
    if rel == "Cargo.toml":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_cargo_toml_diff(violations, old_text, root / rel)
        return
    if rel == "clippy.toml":
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        check_clippy_toml_diff(violations, old_text, root / rel)
        return
    if is_workflow_rel_path(rel):
        if status == "D" or not (root / rel).is_file():
            violations.append(f"Workflow file deleted: {rel}")
            return
        new_text = (root / rel).read_text(encoding="utf-8", errors="replace")
        wf_findings, calls_verify = scan_workflow_content(rel, new_text)
        for wf_rel, lineno, rule_name in wf_findings:
            violations.append(f"CI bypass pattern ({rule_name}) in {wf_rel}:{lineno}")
        old_text = git_show_ref_text(root, git_cmd, base_ref, rel)
        if old_text is not None and VERIFY_CALL_RE.search(old_text) and not calls_verify:
            violations.append(f"Workflow {rel} removed scripts/verify.py invocation.")


def run_diff_check(root: Path, base_ref: str) -> int:
    """Inspect protected quality gate files against base_ref for weakening."""
    git_cmd = get_git_bin()
    if git_cmd is None or not in_git_work_tree(root):
        print("FAIL: --diff-check requires a git work tree.")
        return 1

    ref_proc = run_cmd([git_cmd, "rev-parse", "--verify", base_ref], root)
    if ref_proc.returncode != 0:
        print(f"FAIL: Invalid base_ref for --diff-check: {base_ref}")
        return 1

    protected = [
        ".gate-tier.json",
        VERIFY_REL_PATH,
        ".github/workflows",
        "pyproject.toml",
        "tsconfig.json",
        "eslint.config.mjs",
        "package.json",
        "Cargo.toml",
        "clippy.toml",
    ]
    diff_proc = subprocess.run(
        [
            git_cmd,
            "-c",
            "core.quotepath=false",
            "diff",
            "--name-status",
            "-z",
            base_ref,
            "--",
            *protected,
        ],
        cwd=root,
        capture_output=True,
    )
    if diff_proc.returncode != 0:
        err = diff_proc.stderr.decode("utf-8", errors="replace").strip()
        print(f"FAIL: git diff failed: {err}")
        return 1

    untracked_proc = subprocess.run(
        [
            git_cmd,
            "-c",
            "core.quotepath=false",
            "ls-files",
            "-z",
            "--others",
            "--exclude-standard",
            "--",
            *protected,
        ],
        cwd=root,
        capture_output=True,
    )
    if untracked_proc.returncode != 0:
        err = untracked_proc.stderr.decode("utf-8", errors="replace").strip()
        print(f"FAIL: git ls-files failed: {err}")
        return 1

    entries = [
        item.decode("utf-8", errors="replace") for item in diff_proc.stdout.split(b"\x00") if item
    ]
    violations: list[str] = []
    inspected: set[str] = set()
    idx = 0
    while idx < len(entries):
        status = entries[idx]
        idx += 1
        if status.startswith(("R", "C")) and idx + 1 < len(entries):
            old_rel = entries[idx].replace("\\", "/")
            new_rel = entries[idx + 1].replace("\\", "/")
            idx += 2
            inspected.update({old_rel, new_rel})
            if status.startswith("R"):
                if old_rel == VERIFY_REL_PATH:
                    violations.append(f"Protected file {VERIFY_REL_PATH} was modified or renamed.")
                elif old_rel == ".gate-tier.json":
                    violations.append("Protected file .gate-tier.json was deleted or renamed.")
                elif is_workflow_rel_path(old_rel):
                    violations.append(f"Workflow file deleted or renamed: {old_rel}")
                elif old_rel in PROTECTED_CONFIG_FILES:
                    violations.append(f"Protected config {old_rel} was deleted or renamed.")
            inspect_protected_path(root, git_cmd, base_ref, "A", new_rel, violations)
            continue
        if idx >= len(entries):
            break
        rel = entries[idx].replace("\\", "/")
        idx += 1
        inspected.add(rel)
        inspect_protected_path(root, git_cmd, base_ref, status, rel, violations)

    for rel in parse_z_paths(untracked_proc.stdout):
        if rel in inspected:
            continue
        inspected.add(rel)
        inspect_protected_path(root, git_cmd, base_ref, "A", rel, violations)

    shadow_configs = (
        ".ruff.toml",
        "ruff.toml",
        "mypy.ini",
        ".mypy.ini",
        "setup.cfg",
        ".coveragerc",
    )
    for shadow_name in shadow_configs:
        if (root / shadow_name).is_file() and git_show_ref_text(
            root, git_cmd, base_ref, shadow_name
        ) is None:
            violations.append(
                f"Added unmanaged override config {shadow_name} (shadows pyproject.toml)."
            )

    if violations:
        for item in violations:
            print(f"FAIL: diff-check: {item}")
        return 1

    print(f"PASS: diff-check ({len(inspected)} protected files inspected)")
    return 0


VALID_DTCG_TYPES = frozenset(
    {
        "color",
        "dimension",
        "fontFamily",
        "fontWeight",
        "duration",
        "cubicBezier",
        "number",
        "shadow",
        "typography",
        "strokeStyle",
        "border",
        "transition",
        "gradient",
    }
)
MAX_DTCG_DEPTH = 64
RAW_CSS_COLOR_RE = re.compile(
    r"(?i):[^;{}]*(?:#[0-9a-f]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch|color|color-mix)\s*\()"
)
CSS_BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)
CSS_URL_RE = re.compile(r"(?i)\burl\s*\([^)]*\)")
CSS_ALLOW_REASON_RE = re.compile(r"/\*\s*design-token-allow:\s*\S")
OUTLINE_NONE_RE = re.compile(
    r"(?i)\boutline(?:-(?:width|style))?\s*:\s*(?:0(?:\.\d+)?(?:px|rem|em|%)?|none)\b"
)


def _color_value_to_rgb(value: object) -> tuple[int, int, int] | None:
    if isinstance(value, dict):
        if value.get("colorSpace") == "srgb" and isinstance(value.get("components"), list):
            comps = value["components"]
            if len(comps) >= 3 and all(
                isinstance(c, (int, float)) and not isinstance(c, bool) for c in comps[:3]
            ):
                return (
                    max(0, min(255, round(float(comps[0]) * 255))),
                    max(0, min(255, round(float(comps[1]) * 255))),
                    max(0, min(255, round(float(comps[2]) * 255))),
                )
        hex_field = value.get("hex")
        if isinstance(hex_field, str):
            value = hex_field
        else:
            return None
    if not isinstance(value, str):
        return None
    raw = value.strip()
    if not raw.startswith("#"):
        return None
    hex_body = raw[1:]
    if len(hex_body) in (3, 4) and all(ch in "0123456789abcdefABCDEF" for ch in hex_body):
        return (
            int(hex_body[0] * 2, 16),
            int(hex_body[1] * 2, 16),
            int(hex_body[2] * 2, 16),
        )
    if len(hex_body) in (6, 8) and all(ch in "0123456789abcdefABCDEF" for ch in hex_body):
        return (int(hex_body[0:2], 16), int(hex_body[2:4], 16), int(hex_body[4:6], 16))
    return None


def _rel_luminance(rgb: tuple[int, int, int]) -> float:
    def _lin(ch: int) -> float:
        s = ch / 255.0
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _lin(rgb[0]) + 0.7152 * _lin(rgb[1]) + 0.0722 * _lin(rgb[2])


def _wcag_contrast(val_a: object, val_b: object) -> float | None:
    rgb_a = _color_value_to_rgb(val_a)
    rgb_b = _color_value_to_rgb(val_b)
    if rgb_a is None or rgb_b is None:
        return None
    la = _rel_luminance(rgb_a)
    lb = _rel_luminance(rgb_b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def _flatten_dtcg_tokens(
    node: dict[str, object],
    prefix: str,
    inherited_type: str | None,
    out: dict[str, tuple[str, object]],
    errors: list[str],
    depth: int = 0,
) -> None:
    if depth > MAX_DTCG_DEPTH:
        errors.append(f"design/tokens.json:{prefix}: nesting exceeded {MAX_DTCG_DEPTH}")
        return
    group_type = node.get("$type")
    if group_type is not None:
        if not isinstance(group_type, str) or group_type not in VALID_DTCG_TYPES:
            errors.append(f"design/tokens.json:{prefix or 'root'}: invalid $type {group_type!r}")
            group_type = inherited_type
    else:
        group_type = inherited_type

    if "$value" in node:
        if not group_type:
            errors.append(f"design/tokens.json:{prefix}: missing $type on token")
        else:
            out[prefix] = (str(group_type), node["$value"])
        return

    for key, val in node.items():
        if key.startswith("$"):
            continue
        child_path = f"{prefix}.{key}" if prefix else key
        if isinstance(val, dict):
            _flatten_dtcg_tokens(
                val, child_path, str(group_type) if group_type else None, out, errors, depth + 1
            )
        else:
            errors.append(f"design/tokens.json:{child_path}: expected token or group object")


def _resolve_dtcg_value(
    path: str,
    tokens: dict[str, tuple[str, object]],
    seen: set[str],
) -> tuple[object | None, str | None]:
    if path in seen:
        return None, f"circular token alias at {path}"
    if path not in tokens:
        return None, f"unresolved token alias {{{path}}}"
    _tok_type, raw_val = tokens[path]
    if isinstance(raw_val, str) and raw_val.startswith("{") and raw_val.endswith("}"):
        target = raw_val[1:-1].strip()
        return _resolve_dtcg_value(target, tokens, seen | {path})
    return raw_val, None


def _strip_css_comments_preserve_lines(text: str) -> str:
    return CSS_BLOCK_COMMENT_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def _read_ui_text(root: Path, rel: str, pre_commit: bool, git_ready: bool) -> str | None:
    if pre_commit and git_ready:
        staged = set(get_staged_paths(root, "ACMR"))
        if rel in staged:
            return read_staged_blob(root, rel).decode("utf-8", errors="replace")
    target = root / rel
    if not target.is_file():
        return None
    return target.read_text(encoding="utf-8", errors="replace")


def check_design_tokens(root: Path, pre_commit: bool, git_ready: bool) -> bool:
    """Validate W3C DTCG v2025.10 tokens, WCAG 2.2 AA contrast pairs, and CSS hygiene."""
    violations: list[str] = []
    tokens_text = _read_ui_text(root, "design/tokens.json", pre_commit, git_ready)
    css_text = _read_ui_text(root, "design/tokens.css", pre_commit, git_ready)
    css_file = root / "design" / "tokens.css"

    checked_pairs = 0
    resolved_light_hex: dict[str, str] = {}
    if tokens_text is None:
        violations.append("Missing design/tokens.json (W3C DTCG token source).")
    else:
        try:
            raw_tokens = json.loads(tokens_text)
        except json.JSONDecodeError as exc:
            violations.append(f"design/tokens.json invalid JSON: {exc}")
            raw_tokens = None

        if isinstance(raw_tokens, dict):
            flat: dict[str, tuple[str, object]] = {}
            _flatten_dtcg_tokens(raw_tokens, "", None, flat, violations)
            resolved: dict[str, object] = {}
            for tok_path, (tok_type, _raw) in flat.items():
                val, err = _resolve_dtcg_value(tok_path, flat, set())
                if err:
                    violations.append(f"design/tokens.json:{tok_path}: {err}")
                else:
                    resolved[tok_path] = val
                    if tok_type == "color" and _color_value_to_rgb(val) is None:
                        violations.append(
                            f"design/tokens.json:{tok_path}: unparseable color value {val!r}"
                        )

            contrast_pairs: tuple[tuple[str, str, float], ...] = (
                ("on-surface", "surface", 4.5),
                ("on-surface", "surface-container", 4.5),
                ("on-surface", "surface-container-highest", 4.5),
                ("on-surface-variant", "surface", 4.5),
                ("on-surface-variant", "surface-container-highest", 4.5),
                ("on-primary", "primary", 4.5),
                ("on-primary-container", "primary-container", 4.5),
                ("on-secondary", "secondary", 4.5),
                ("on-error", "error", 4.5),
                ("on-error-container", "error-container", 4.5),
                ("outline", "surface", 3.0),
                ("focus-ring", "surface", 3.0),
            )
            for mode in ("light", "dark"):
                prefix = f"sys.color.{mode}."
                if any(k.startswith(prefix) for k in resolved):
                    for fg_name, bg_name, min_ratio in contrast_pairs:
                        fg = resolved.get(prefix + fg_name)
                        bg = resolved.get(prefix + bg_name)
                        if fg is not None and bg is not None:
                            ratio = _wcag_contrast(fg, bg)
                            if ratio is None:
                                violations.append(
                                    f"WCAG contrast unparseable ({mode}): {fg_name} on {bg_name}"
                                )
                            else:
                                checked_pairs += 1
                                if ratio < min_ratio:
                                    violations.append(
                                        f"WCAG contrast fail ({mode}): {fg_name} on "
                                        f"{bg_name} is {ratio:.2f}:1 (< {min_ratio}:1)"
                                    )
            for k, v in resolved.items():
                if k.startswith("sys.color.light."):
                    rgb = _color_value_to_rgb(v)
                    if rgb is not None:
                        name = k.removeprefix("sys.color.light.")
                        resolved_light_hex[name] = f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
            if checked_pairs == 0:
                violations.append("WCAG contrast gate checked 0 token pairs (fail-closed).")
        elif raw_tokens is not None:
            violations.append("design/tokens.json root must be a JSON object.")

    if css_text is None:
        violations.append("Missing design/tokens.css (semantic CSS variables).")
    else:
        css_uncommented = _strip_css_comments_preserve_lines(css_text)
        if ":focus-visible" not in css_uncommented:
            violations.append("design/tokens.css missing active :focus-visible rule (WCAG 2.2).")
        if "prefers-reduced-motion" not in css_uncommented:
            violations.append("design/tokens.css missing active prefers-reduced-motion rule.")
        for name, expected_hex in resolved_light_hex.items():
            if f"--md-sys-color-{name}:" not in css_uncommented:
                violations.append(
                    f"design/tokens.css drift: missing --md-sys-color-{name} ({expected_hex})"
                )

    css_files = [
        path
        for path in iter_project_files(root, git_ready)
        if path.suffix.lower() in {".css", ".scss"} and path.resolve() != css_file.resolve()
    ]
    for path in css_files:
        rel = path.relative_to(root).as_posix()
        raw_css = _read_ui_text(root, rel, pre_commit, git_ready)
        if raw_css is None:
            continue
        raw_lines = raw_css.splitlines()
        uncommented = _strip_css_comments_preserve_lines(raw_css)
        cleaned_lines = uncommented.splitlines()
        for idx, line in enumerate(cleaned_lines, start=1):
            raw_line = raw_lines[idx - 1] if idx - 1 < len(raw_lines) else ""
            cleaned = CSS_URL_RE.sub("url()", line)
            if OUTLINE_NONE_RE.search(cleaned):
                violations.append(
                    f"{rel}:{idx}: outline: none/0 removes keyboard focus indicator (WCAG 2.2)"
                )
            if CSS_ALLOW_REASON_RE.search(raw_line):
                continue
            if RAW_CSS_COLOR_RE.search(cleaned):
                violations.append(
                    f"{rel}:{idx}: hardcoded color literal outside design/tokens.css "
                    "(use var(--md-sys-color-*) or add /* design-token-allow: <reason> */)"
                )
        collapsed = CSS_URL_RE.sub("url()", re.sub(r"\s+", " ", uncommented))
        if (
            not CSS_ALLOW_REASON_RE.search(raw_css)
            and RAW_CSS_COLOR_RE.search(collapsed)
            and not any(
                v.startswith(f"{rel}:") and "hardcoded color literal" in v for v in violations
            )
        ):
            violations.append(f"{rel}: multiline hardcoded color literal outside design/tokens.css")

    if violations:
        for item in violations:
            print(f"FAIL: design-tokens: {item}")
        return False

    print(
        f"PASS: design-tokens ({checked_pairs} WCAG pairs, {len(css_files)} external stylesheets checked)"
    )
    return True


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments for the verification runner."""
    default_root = Path(__file__).resolve().parent.parent
    parser = argparse.ArgumentParser(description="Run project quality gate checks.")
    parser.add_argument(
        "--pre-commit",
        action="store_true",
        help="Scan staged git content and run fast commit checks.",
    )
    parser.add_argument(
        "--allow-missing-tools",
        action="store_true",
        help="Warn and continue when a required tool is absent outside CI.",
    )
    parser.add_argument(
        "--root",
        type=Path,
        default=default_root,
        help="Project root directory.",
    )
    parser.add_argument(
        "--diff-check",
        nargs="?",
        const="HEAD",
        default=None,
        metavar="BASE_REF",
        help="Inspect protected gate files for weakening against BASE_REF.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run all quality gate checks and return the process exit code."""
    args = parse_args(argv)
    root = args.root.resolve()

    if args.diff_check is not None:
        return run_diff_check(root, str(args.diff_check))

    is_ci = os.environ.get("CI", "").strip().lower() in {"1", "true", "yes"}
    if args.allow_missing_tools and is_ci:
        print("FAIL: --allow-missing-tools is forbidden when CI is enabled.")
        return 1

    try:
        cfg = load_gate_config(root)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1

    git_ready = in_git_work_tree(root)
    results: list[tuple[bool, str]] = [
        (check_secrets(root, args.pre_commit, git_ready), "secret scan"),
        (check_ci_workflows(root, args.pre_commit, git_ready), "CI workflow scan"),
        (
            check_skipped_tests(root, cfg.stack, args.pre_commit, git_ready),
            "skip-test scan",
        ),
    ]
    if cfg.ui:
        results.append(
            (check_design_tokens(root, args.pre_commit, git_ready), "design token & a11y gate")
        )

    if cfg.stack == "python":
        results.extend(
            verify_python(root, cfg, args.pre_commit, args.allow_missing_tools, git_ready)
        )
    elif cfg.stack == "ts":
        results.extend(verify_ts(root, cfg, args.pre_commit, args.allow_missing_tools, git_ready))
    else:
        results.extend(verify_rust(root, cfg, args.pre_commit, args.allow_missing_tools, git_ready))

    passed = sum(1 for ok, _ in results if ok)
    failed_labels = [label for ok, label in results if not ok]
    print(f"SUMMARY: {len(failed_labels)} failed, {passed} passed")
    if failed_labels:
        print(f"FAILED CHECKS: {', '.join(failed_labels)}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''
    return template.replace("__DEFAULT_TIER__", tier)


def run_git(git_cmd: str, args: list[str], cwd: Path) -> subprocess.CompletedProcess[str]:
    """Run git with UTF-8 output capture."""
    return subprocess.run(  # noqa: S603  # justify: Execute resolved git binary with fixed arguments.
        [git_cmd, *args],
        cwd=cwd,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


def resolve_git_hook_path(git_cmd: str, target_dir: Path) -> Path:
    """Resolve the pre-commit hook path using git rev-parse --git-path."""
    proc = run_git(git_cmd, ["rev-parse", "--git-path", "hooks/pre-commit"], target_dir)
    if proc.returncode != 0 or not proc.stdout.strip():
        return target_dir / ".git" / "hooks" / "pre-commit"
    raw_path = Path(proc.stdout.strip())
    if raw_path.is_absolute():
        return raw_path
    return target_dir / raw_path


def setup_git_and_hook(target_dir: Path, force: bool) -> int:
    """Initialize git if absent and install the pre-commit hook."""
    git_cmd = shutil.which("git")
    if git_cmd is None:
        print("FAIL: git executable is required when --no-git is not set.")
        return 1

    check_proc = run_git(git_cmd, ["rev-parse", "--is-inside-work-tree"], target_dir)
    need_init = check_proc.returncode != 0 or check_proc.stdout.strip() != "true"
    if not need_init:
        top_proc = run_git(git_cmd, ["rev-parse", "--show-toplevel"], target_dir)
        if top_proc.returncode != 0 or not top_proc.stdout.strip():
            need_init = True
        else:
            toplevel = Path(top_proc.stdout.strip()).resolve()
            if toplevel != target_dir.resolve():
                need_init = True

    if need_init:
        init_proc = run_git(git_cmd, ["init"], target_dir)
        if init_proc.returncode != 0:
            detail = init_proc.stderr.strip() or init_proc.stdout.strip()
            print(f"FAIL: git init failed: {detail}")
            return 1

    hook_path = resolve_git_hook_path(git_cmd, target_dir)
    if hook_path.exists() and not force:
        print(f"SKIP (exists): {hook_path}")
    else:
        write_utf8_lf(hook_path, render_pre_commit_hook())
    if hook_path.exists():
        os.chmod(hook_path, 0o700)
    return 0


def run_commit_zero(target_dir: Path) -> int:
    """Create initial Commit 0 when no commits exist and git identity is configured."""
    git_cmd = shutil.which("git")
    if git_cmd is None:
        print("NOTE: git executable not found; skipping Commit 0.")
        return 0

    head_proc = run_git(git_cmd, ["rev-parse", "--verify", "HEAD"], target_dir)
    if head_proc.returncode == 0:
        print("SKIP (commits exist): Commit 0 skipped.")
        return 0

    name_proc = run_git(git_cmd, ["config", "user.name"], target_dir)
    email_proc = run_git(git_cmd, ["config", "user.email"], target_dir)
    if (
        name_proc.returncode != 0
        or not name_proc.stdout.strip()
        or email_proc.returncode != 0
        or not email_proc.stdout.strip()
    ):
        print(
            "NOTE: git user.name or user.email is unset; skipping Commit 0. "
            'Configure git identity and run: git add -A && git commit -m "chore: initialize commit-0 quality gates"'
        )
        return 0

    add_proc = run_git(git_cmd, ["add", "-A"], target_dir)
    if add_proc.returncode != 0:
        detail = add_proc.stderr.strip() or add_proc.stdout.strip()
        print(f"NOTE: git add -A failed ({detail}); skipping Commit 0.")
        return 0

    commit_proc = run_git(
        git_cmd, ["commit", "-m", "chore: initialize commit-0 quality gates"], target_dir
    )
    if commit_proc.returncode != 0:
        detail = commit_proc.stderr.strip() or commit_proc.stdout.strip()
        print(
            f"NOTE: Commit 0 did not complete ({detail}). "
            "Install stack dev tools and run: "
            'git commit -m "chore: initialize commit-0 quality gates"'
        )
        return 0

    print("OK: Created Commit 0.")
    return 0


def cmd_init(args: argparse.Namespace) -> int:
    """Execute the init subcommand."""
    target_dir: Path = args.target_dir
    stack: str = args.stack
    tier: str = args.tier
    isolated: bool = args.isolated
    ui: bool = args.ui
    no_git: bool = args.no_git
    no_commit: bool = args.no_commit
    force: bool = args.force

    target_dir.mkdir(parents=True, exist_ok=True)
    raw_name = target_dir.resolve().name or target_dir.name
    dist_name = sanitize_dist_name(raw_name)
    pkg_name = sanitize_package_name(raw_name)
    crate_name = sanitize_crate_name(raw_name)

    files: list[tuple[str, str]] = [
        ("scripts/verify.py", render_verify_py(tier)),
        (".github/workflows/ci.yml", render_ci_yml(stack, tier)),
        (".github/CODEOWNERS", render_codeowners(stack, ui=ui)),
        (".github/BRANCH_PROTECTION.md", render_branch_protection_md()),
        (".gitignore", render_gitignore()),
        (".gitattributes", render_gitattributes()),
        ("ACCEPTANCE.md", render_acceptance_md(ui=ui)),
        ("AGENTS.md", render_agents_md()),
    ]
    if ui:
        tokens_json = render_design_tokens_json()
        files.extend(
            [
                ("design/tokens.json", tokens_json),
                ("design/tokens.css", render_design_tokens_css(tokens_json)),
            ]
        )

    if stack == "python":
        files.extend(
            [
                ("pyproject.toml", render_pyproject_toml(dist_name)),
                (f"src/{pkg_name}/__init__.py", render_python_init_py()),
                ("tests/__init__.py", '"""Test package."""\n'),
                ("tests/test_smoke.py", render_python_test_smoke_py(pkg_name)),
            ]
        )
    elif stack == "ts":
        files.extend(
            [
                ("tsconfig.json", render_tsconfig_json()),
                ("package.json", render_package_json(dist_name)),
                ("eslint.config.mjs", render_eslint_config_mjs()),
                ("src/index.mjs", render_ts_index_mjs()),
                ("tests/smoke.test.mjs", render_ts_smoke_test_mjs()),
            ]
        )
    else:
        files.extend(
            [
                ("Cargo.toml", render_cargo_toml(crate_name)),
                ("clippy.toml", render_clippy_toml()),
                ("src/lib.rs", render_rust_lib_rs()),
            ]
        )

    if isolated:
        files.append((".private-project", "isolated=true\n"))

    for rel_path, content in files:
        write_managed_file(target_dir, rel_path, content, force=force)

    verify_path = target_dir / "scripts" / "verify.py"
    verify_sha256 = hashlib.sha256(verify_path.read_bytes()).hexdigest()
    write_managed_file(
        target_dir,
        ".gate-tier.json",
        render_gate_tier_json(stack, tier, isolated, verify_sha256, ui=ui),
        force=force,
    )

    if not no_git:
        rc = setup_git_and_hook(target_dir, force=force)
        if rc != 0:
            return rc
        if not no_commit:
            run_commit_zero(target_dir)

    print(f"OK: Initialized {stack} quality gate at tier {tier} in {target_dir}")
    return 0


def detect_stack(target_dir: Path) -> str:
    """Detect the primary stack of an existing repository from manifests or files."""
    manifest_hits: list[str] = []
    if (target_dir / "Cargo.toml").is_file():
        manifest_hits.append("rust")
    if (target_dir / "package.json").is_file() or (target_dir / "tsconfig.json").is_file():
        manifest_hits.append("ts")
    if any(
        (target_dir / name).is_file()
        for name in ("pyproject.toml", "requirements.txt", "setup.py", "setup.cfg")
    ):
        manifest_hits.append("python")

    if len(manifest_hits) == 1:
        return manifest_hits[0]
    if len(manifest_hits) > 1:
        joined = ", ".join(manifest_hits)
        raise ValueError(
            f"Multiple stacks detected ({joined}); pass --stack explicitly."
        )

    ext_hits: set[str] = set()
    scan_dirs = [target_dir]
    src_dir = target_dir / "src"
    if src_dir.is_dir():
        scan_dirs.append(src_dir)
    for folder in scan_dirs:
        for child in folder.iterdir():
            if not child.is_file():
                continue
            suffix = child.suffix.lower()
            if suffix == ".rs":
                ext_hits.add("rust")
            elif suffix in {".ts", ".tsx", ".js", ".mjs", ".cjs"}:
                ext_hits.add("ts")
            elif suffix == ".py":
                ext_hits.add("python")

    if len(ext_hits) == 1:
        return next(iter(ext_hits))
    if len(ext_hits) > 1:
        joined = ", ".join(sorted(ext_hits))
        raise ValueError(
            f"Multiple stacks detected from source files ({joined}); pass --stack explicitly."
        )
    raise ValueError("Could not detect project stack; pass --stack {python,ts,rust}.")


def render_adopt_agents_block() -> str:
    """Build the fenced quality-gate contract appended to an existing AGENTS.md."""
    return (
        f"{ADOPT_AGENTS_BEGIN}\n"
        "## Quality Gates\n"
        "- Read `ACCEPTANCE.md` and `.gate-tier.json` before making changes.\n"
        "- Run `python3 scripts/verify.py` (or `python scripts/verify.py`) and confirm exit code `0`.\n"
        "- Never bypass hooks, silence failures, weaken gates, or commit secrets or private host paths.\n"
        "- Refresh live primary standards when network and confidentiality allow, and run independent\n"
        "  blind architecture and adversarial red-team review on security, data, or release changes.\n"
        f"{ADOPT_AGENTS_END}\n"
    )


def merge_adopt_agents_md(target_dir: Path, force: bool) -> None:
    """Create AGENTS.md or update/append the fenced quality-gate block without wiping rules."""
    agents_path = target_dir / "AGENTS.md"
    if not agents_path.exists():
        write_utf8_lf(agents_path, render_agents_md())
        return
    existing = agents_path.read_text(encoding="utf-8", errors="replace")
    block = render_adopt_agents_block()
    pattern = re.compile(
        re.escape(ADOPT_AGENTS_BEGIN) + r".*?" + re.escape(ADOPT_AGENTS_END) + r"\n?",
        re.S,
    )
    if pattern.search(existing):
        updated = pattern.sub(lambda _m: block, existing, count=1)
        if updated != existing or force:
            write_utf8_lf(agents_path, updated)
        else:
            print("SKIP (in step): AGENTS.md")
        return
    if "scripts/verify.py" in existing and not force:
        print("SKIP (exists): AGENTS.md (already references scripts/verify.py)")
        return
    sep = "\n" if existing.endswith("\n") else "\n\n"
    write_utf8_lf(agents_path, existing + sep + block)


def cmd_adopt(args: argparse.Namespace) -> int:
    """Adopt quality gates non-destructively in an already-existing repository."""
    target_dir: Path = args.target_dir
    tier: str = args.tier
    isolated: bool = args.isolated
    ui: bool = args.ui
    no_git: bool = args.no_git
    force: bool = args.force

    if not target_dir.is_dir():
        print(f"FAIL: Target directory does not exist: {target_dir}")
        return 1

    gate_file = target_dir / ".gate-tier.json"
    if gate_file.exists() and not force:
        print(
            f"FAIL: {gate_file} already exists; use 'upgrade-tier' or pass --force."
        )
        return 1

    verify_path = target_dir / "scripts" / "verify.py"
    if verify_path.exists() and not force:
        print(
            f"FAIL: {verify_path} already exists; inspect it and pass --force "
            "to replace with the managed gate runner."
        )
        return 1

    stack: str
    if args.stack:
        stack = str(args.stack)
    else:
        try:
            stack = detect_stack(target_dir)
        except ValueError as exc:
            print(f"FAIL: {exc}")
            return 1

    managed_files: list[tuple[str, str]] = [
        ("scripts/verify.py", render_verify_py(tier)),
        (".github/CODEOWNERS", render_codeowners(stack, ui=ui)),
        (".github/BRANCH_PROTECTION.md", render_branch_protection_md()),
        ("ACCEPTANCE.md", render_acceptance_md(ui=ui)),
    ]
    if ui:
        tokens_json = render_design_tokens_json()
        managed_files.extend(
            [
                ("design/tokens.json", tokens_json),
                ("design/tokens.css", render_design_tokens_css(tokens_json)),
            ]
        )
    if isolated:
        managed_files.append((".private-project", "isolated=true\n"))

    for rel_path, content in managed_files:
        write_managed_file(target_dir, rel_path, content, force=force)

    # Preserve an unrelated pre-existing ci.yml by installing a companion workflow.
    default_ci_rel = ".github/workflows/ci.yml"
    default_ci_path = target_dir / default_ci_rel
    ci_rel = default_ci_rel
    if default_ci_path.is_file():
        ci_existing = default_ci_path.read_text(encoding="utf-8", errors="replace")
        if "GATE_TIER:" not in ci_existing:
            ci_rel = ".github/workflows/quality-gates.yml"
            print(
                "NOTE: Existing .github/workflows/ci.yml preserved; "
                f"writing managed gate workflow to {ci_rel}."
            )
    write_managed_file(
        target_dir,
        ci_rel,
        render_ci_yml(stack, tier),
        force=force,
    )

    gitignore_path = target_dir / ".gitignore"
    if not gitignore_path.exists() or force:
        write_utf8_lf(gitignore_path, render_gitignore())
    else:
        gi_text = gitignore_path.read_text(encoding="utf-8", errors="replace")
        has_env_ignore = any(
            line.strip() in {".env", ".env*", "/.env", "*.env"}
            for line in gi_text.splitlines()
        )
        if not has_env_ignore:
            print("WARN: Existing .gitignore does not ignore .env; add '.env' and '.env.*'.")
        print("SKIP (exists): .gitignore")

    merge_adopt_agents_md(target_dir, force=force)

    verify_sha256 = hashlib.sha256(verify_path.read_bytes()).hexdigest()
    write_utf8_lf(
        gate_file,
        render_gate_tier_json(
            stack, tier, isolated, verify_sha256, ui=ui, ci_workflow=ci_rel
        ),
    )

    if not no_git:
        rc = setup_git_and_hook(target_dir, force=force)
        if rc != 0:
            return rc

    print(f"OK: Adopted {stack} quality gate at tier {tier} in {target_dir}")
    print("NEXT: Run 'python scripts/verify.py --allow-missing-tools' to measure baseline gaps.")
    return 0


def load_tier_state(gate_file: Path) -> dict[str, object]:
    """Load and validate an existing .gate-tier.json file."""
    if not gate_file.is_file():
        raise ValueError(f"Missing .gate-tier.json at {gate_file}")
    try:
        raw_data = json.loads(gate_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Invalid .gate-tier.json: {exc}") from exc

    if not isinstance(raw_data, dict):
        raise ValueError(".gate-tier.json must contain a JSON object.")

    stack = raw_data.get("stack")
    if not isinstance(stack, str) or stack not in VALID_STACKS:
        raise ValueError(f"Invalid stack in .gate-tier.json: {stack!r}")

    tier = raw_data.get("tier")
    if not isinstance(tier, str) or tier not in VALID_TIERS:
        raise ValueError(f"Invalid tier in .gate-tier.json: {tier!r}")

    floor = raw_data.get("coverage_floor")
    if floor is not None and (
        isinstance(floor, bool)
        or not isinstance(floor, (int, float))
        or not 0 <= float(floor) <= 100
    ):
        raise ValueError(f"Invalid coverage_floor in .gate-tier.json: {floor!r}")

    history = raw_data.get("history")
    if history is not None and not isinstance(history, list):
        raise ValueError("Invalid history field in .gate-tier.json.")

    return dict(raw_data)


def update_ci_workflow_for_tier(ci_text: str, stack: str, new_tier: str) -> str:
    """Update GATE_TIER and Rust coverage step inside ci.yml text."""
    gate_pattern = re.compile(
        r'^([ \t]*GATE_TIER:[ \t]*)(?:["\']?)(?:basic|standard|full)(?:["\']?)([ \t]*)$',
        re.MULTILINE,
    )
    updated_ci, gate_count = gate_pattern.subn(rf"\g<1>{new_tier}\g<2>", ci_text)
    if gate_count == 0:
        raise ValueError("Missing GATE_TIER anchor in .github/workflows/ci.yml.")

    if stack == "rust":
        if new_tier == "full" and "cargo-llvm-cov" not in updated_ci:
            run_step_anchor = re.compile(
                r"^([ \t]*-[ \t]+name:[ \t]+Run quality gates[ \t]*\r?\n)",
                re.MULTILINE,
            )
            updated_ci, anchor_count = run_step_anchor.subn(
                RUST_LLVM_COV_STEP + r"\g<1>", updated_ci, count=1
            )
            if anchor_count == 0:
                raise ValueError(
                    "Missing 'Run quality gates' step anchor in .github/workflows/ci.yml."
                )
        elif new_tier != "full" and "cargo-llvm-cov" in updated_ci:
            llvm_step_pattern = re.compile(
                r"^[ \t]*-[ \t]+name:[ \t]+Install cargo-llvm-cov[ \t]*\r?\n"
                r"[ \t]*run:[ \t]+cargo install cargo-llvm-cov --locked[ \t]*\r?\n",
                re.MULTILINE,
            )
            updated_ci = llvm_step_pattern.sub("", updated_ci)
            if "cargo-llvm-cov" in updated_ci:
                raise ValueError(
                    "Could not remove custom cargo-llvm-cov step from .github/workflows/ci.yml."
                )

    return updated_ci


def update_verify_py_for_tier(verify_text: str, new_tier: str) -> str:
    """Update DEFAULT_TIER inside scripts/verify.py text."""
    pattern = re.compile(
        r'^(DEFAULT_TIER[ \t]*=[ \t]*["\'])(?:basic|standard|full)(["\'][ \t]*)$',
        re.MULTILINE,
    )
    updated, count = pattern.subn(rf"\g<1>{new_tier}\g<2>", verify_text)
    if count == 0:
        raise ValueError("Missing DEFAULT_TIER anchor in scripts/verify.py.")
    return updated


def _write_temp_file(dest: Path, content: str) -> Path:
    """Write content to a temp file in dest.parent and return its path."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        dir=dest.parent,
        prefix=f".{dest.name}.",
        suffix=".tmp",
        delete=False,
    ) as handle:
        handle.write(content)
        handle.flush()
        os.fsync(handle.fileno())
        return Path(handle.name)


def atomic_write_group(updates: list[tuple[Path, str]]) -> None:
    """Atomically replace a group of files and restore originals if a replace fails."""
    staged: list[tuple[Path, bytes, Path]] = []
    replaced: list[tuple[Path, bytes]] = []
    try:
        for dest, content in updates:
            orig_bytes = dest.read_bytes()
            tmp_path = _write_temp_file(dest, content)
            staged.append((dest, orig_bytes, tmp_path))

        for dest, orig_bytes, tmp_path in staged:
            os.replace(tmp_path, dest)
            replaced.append((dest, orig_bytes))
    except OSError:
        for dest, orig_bytes in reversed(replaced):
            try:
                with tempfile.NamedTemporaryFile(
                    mode="wb",
                    dir=dest.parent,
                    prefix=f".{dest.name}.rollback.",
                    suffix=".tmp",
                    delete=False,
                ) as rb_handle:
                    rb_handle.write(orig_bytes)
                    rb_handle.flush()
                    os.fsync(rb_handle.fileno())
                    rb_tmp = Path(rb_handle.name)
                os.replace(rb_tmp, dest)
            except OSError:
                dest.write_bytes(orig_bytes)
        raise
    finally:
        for _, _, tmp_path in staged:
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)


def cmd_upgrade_tier(args: argparse.Namespace) -> int:
    """Execute the upgrade-tier subcommand atomically."""
    target_dir: Path = args.target_dir
    new_tier: str = args.tier
    allow_downgrade: bool = args.allow_downgrade
    enable_ui: bool = bool(getattr(args, "enable_ui", False))
    reason_clean = str(args.reason).strip()

    gate_file = target_dir / ".gate-tier.json"
    verify_file = target_dir / "scripts" / "verify.py"

    for required in (gate_file, verify_file):
        if not required.is_file():
            print(f"FAIL: Missing required file for upgrade-tier: {required}")
            return 1

    try:
        state = load_tier_state(gate_file)
    except (OSError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1

    ci_rel_obj = state.get("ci_workflow")
    ci_rel = (
        ci_rel_obj
        if isinstance(ci_rel_obj, str) and ci_rel_obj.strip()
        else ".github/workflows/ci.yml"
    )
    workflows_root = (target_dir / ".github" / "workflows").resolve()
    ci_file = (target_dir / ci_rel).resolve()
    try:
        ci_file.relative_to(workflows_root)
    except ValueError:
        print(f"FAIL: Invalid ci_workflow path outside .github/workflows/: {ci_rel}")
        return 1
    if not ci_file.is_file():
        print(f"FAIL: Missing required file for upgrade-tier: {ci_file}")
        return 1

    try:
        ci_text = ci_file.read_text(encoding="utf-8")
        verify_text = verify_file.read_text(encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1

    stack = str(state["stack"])
    current_tier = str(state["tier"])
    current_rank = TIER_RANK[current_tier]
    new_rank = TIER_RANK[new_tier]

    if new_rank < current_rank and (not allow_downgrade or not reason_clean):
        print(
            f"FAIL: Downgrade from {current_tier} to {new_tier} requires "
            "--allow-downgrade and non-empty --reason."
        )
        return 1

    try:
        updated_ci = update_ci_workflow_for_tier(ci_text, stack, new_tier)
        updated_verify = update_verify_py_for_tier(verify_text, new_tier)
    except ValueError as exc:
        print(f"FAIL: {exc}")
        return 1

    if new_rank > current_rank:
        action = "upgrade"
        reason = reason_clean or f"Upgrade tier from {current_tier} to {new_tier}."
    elif new_rank < current_rank:
        action = "downgrade"
        reason = reason_clean
    else:
        action = "confirm"
        reason = reason_clean or f"Confirm tier {new_tier}."

    history_obj = state.get("history")
    history: list[object] = list(history_obj) if isinstance(history_obj, list) else []
    history.append(
        {
            "timestamp": utc_timestamp(),
            "action": action,
            "from_tier": current_tier,
            "to_tier": new_tier,
            "reason": reason,
        }
    )

    new_verify_sha256 = hashlib.sha256(updated_verify.encode("utf-8")).hexdigest()
    state["schema_version"] = SCHEMA_VERSION
    state["template_version"] = TEMPLATE_VERSION
    state["verify_sha256"] = new_verify_sha256
    state["tier"] = new_tier
    state["history"] = history
    if enable_ui:
        state["ui"] = True
        state["design_system"] = "m3-dtcg"
        tokens_json = render_design_tokens_json()
        write_managed_file(target_dir, "design/tokens.json", tokens_json, force=False)
        write_managed_file(
            target_dir, "design/tokens.css", render_design_tokens_css(tokens_json), force=False
        )
        codeowners_path = target_dir / ".github" / "CODEOWNERS"
        if codeowners_path.is_file():
            co_text = codeowners_path.read_text(encoding="utf-8")
            for entry in ("/design/tokens.json @owners", "/design/tokens.css @owners"):
                if entry not in co_text:
                    co_text = co_text.rstrip("\n") + "\n" + entry + "\n"
            write_utf8_lf(codeowners_path, co_text)

    try:
        atomic_write_group(
            [
                (ci_file, updated_ci),
                (verify_file, updated_verify),
                (gate_file, json.dumps(state, indent=2) + "\n"),
            ]
        )
    except OSError as exc:
        print(f"FAIL: Atomic tier update failed: {exc}")
        return 1

    print(f"OK: {action} tier from {current_tier} to {new_tier} in {target_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Create the CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Initialize or upgrade project quality gate configuration."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init",
        help="Initialize quality gate files in a target directory.",
    )
    init_parser.add_argument("target_dir", type=Path, help="Target project directory.")
    init_parser.add_argument(
        "--stack",
        choices=VALID_STACKS,
        required=True,
        help="Project language stack.",
    )
    init_parser.add_argument(
        "--tier",
        choices=VALID_TIERS,
        required=True,
        help="Initial quality gate tier.",
    )
    init_parser.add_argument(
        "--isolated",
        action="store_true",
        help="Mark project as isolated.",
    )
    init_parser.add_argument(
        "--ui",
        action="store_true",
        help="Add W3C DTCG v2025.10 Material Design 3 tokens and WCAG 2.2 CSS/contrast gates.",
    )
    init_parser.add_argument(
        "--no-git",
        action="store_true",
        help="Skip git init and pre-commit hook setup.",
    )
    init_parser.add_argument(
        "--no-commit",
        action="store_true",
        help="Skip creating the initial Commit 0.",
    )
    init_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite files that already exist.",
    )

    upgrade_parser = subparsers.add_parser(
        "upgrade-tier",
        help="Update the active quality gate tier.",
    )
    upgrade_parser.add_argument(
        "target_dir", type=Path, help="Target project directory."
    )
    upgrade_parser.add_argument(
        "--tier",
        choices=VALID_TIERS,
        required=True,
        help="Target quality gate tier.",
    )
    upgrade_parser.add_argument(
        "--allow-downgrade",
        action="store_true",
        help="Allow a lower target tier when a reason is set.",
    )
    upgrade_parser.add_argument(
        "--enable-ui",
        action="store_true",
        help="Enable W3C DTCG Material Design 3 tokens and WCAG 2.2 CSS/contrast gates.",
    )
    upgrade_parser.add_argument(
        "--reason",
        default="",
        help="Reason for the tier change.",
    )

    adopt_parser = subparsers.add_parser(
        "adopt",
        help="Adopt quality gates non-destructively in an existing repository.",
    )
    adopt_parser.add_argument("target_dir", type=Path, help="Existing project directory.")
    adopt_parser.add_argument(
        "--stack",
        choices=VALID_STACKS,
        default=None,
        help="Project language stack (auto-detected when omitted).",
    )
    adopt_parser.add_argument(
        "--tier",
        choices=VALID_TIERS,
        default="basic",
        help="Initial adopted quality gate tier (default: basic).",
    )
    adopt_parser.add_argument(
        "--isolated",
        action="store_true",
        help="Mark project as isolated (.private-project).",
    )
    adopt_parser.add_argument(
        "--ui",
        action="store_true",
        help="Add W3C DTCG v2025.10 Material Design 3 tokens and WCAG 2.2 CSS/contrast gates.",
    )
    adopt_parser.add_argument(
        "--no-git",
        action="store_true",
        help="Skip git and pre-commit hook setup.",
    )
    adopt_parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite managed gate files that already exist.",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    """Parse CLI arguments and run the selected subcommand."""
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "init":
        return cmd_init(args)
    if args.command == "adopt":
        return cmd_adopt(args)
    if args.command == "upgrade-tier":
        return cmd_upgrade_tier(args)
    parser.print_help()
    return 2


if __name__ == "__main__":
    sys.exit(main())
