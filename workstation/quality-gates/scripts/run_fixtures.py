#!/usr/bin/env python3
"""Run each gate check against the planted-defect fixtures and require the expected verdict.

fixtures/<name>/expect.json: {"command": "<the gate step's command>", "expect": "fail" | "pass"}
A fixture expected to fail that passes means the gate stopped checking: exit 1.
"""
import json, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent / "fixtures"
bad = 0
cases = sorted(root.glob("*/expect.json"))
if not cases:
    print("no fixtures found: a gate with no fixtures is unproven")
    sys.exit(1)
for spec_path in cases:
    spec = json.loads(spec_path.read_text())
    rc = subprocess.run(spec["command"], shell=True, cwd=spec_path.parent).returncode
    got = "pass" if rc == 0 else "fail"
    ok = got == spec["expect"]
    bad += not ok
    print(f"{'ok  ' if ok else 'BAD '} {spec_path.parent.name}: expected {spec['expect']}, got {got} (exit {rc})")
print(f"{len(cases) - bad} of {len(cases)} fixtures gave the expected verdict")
sys.exit(1 if bad else 0)
