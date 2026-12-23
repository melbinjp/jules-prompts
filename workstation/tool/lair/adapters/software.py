"""Software adapter: git, the repository's verify command, CI and GitHub are this plugin, not the core."""
from __future__ import annotations

from ..core_util import DEFAULT_PROTECTED, GateError, git, head_tree, is_clean, matches_any
from .base import Adapter


class Software(Adapter):
    name = "software"
    allowed = ("command", "file", "document", "record", "attestation", "measurement")
    must_include = (("command",),)

    def config(self, ws, ref: str | None = None) -> dict:
        """The repository's config; with ref, as committed there (the base, so a task cannot loosen it)."""
        import json
        if ref:
            try:
                cfg = json.loads(git(ws.root, "show", f"{ref}:.lair/config.json"))
            except (GateError, ValueError):
                raise GateError(".lair/config.json missing on the base: the repository has not adopted the workstation")
            return cfg
        p = ws.root / ".lair" / "config.json"
        if not p.exists():
            raise GateError(".lair/config.json missing: the repository has not adopted the workstation")
        cfg = json.loads(p.read_text(encoding="utf-8"))
        if not cfg.get("verify"):
            raise GateError(".lair/config.json has no 'verify' command")
        return cfg

    def validate_spec(self, spec, ws):
        super().validate_spec(spec, ws)
        if not spec.get("scope", {}).get("paths"):
            raise ValueError("software spec needs scope.paths: the files or globs the task may change")

    def prepare(self, task, spec, ws):
        name = f"task/{task}"
        if git(ws.root, "branch", "--list", name):
            raise GateError(f"branch {name} already exists")
        git(ws.root, "switch", "-c", name)
        return {"branch": name, "base": git(ws.root, "rev-parse", "HEAD")}

    def pre_verify(self, task, spec, ws, recs):
        if not is_clean(ws.root):
            raise GateError("commit your work first: verify runs on the committed tree only")
        base = recs[2]["data"]["adapter"]["software"]["base"]
        cfg = self.config(ws, base)
        changed = [p for p in git(ws.root, "diff", "--name-only", f"{base}...HEAD").splitlines() if p]
        if not changed:
            raise GateError("no committed changes since the branch was created")
        bad = [p for p in changed if matches_any(p, cfg.get("protected", DEFAULT_PROTECTED))]
        if bad:
            raise GateError(f"protected files changed: {', '.join(bad)}")
        outside = [p for p in changed if not matches_any(p, spec["scope"]["paths"] + [".lair/tasks/**"])]
        if outside:
            raise GateError(f"changes outside spec.scope.paths: {', '.join(outside)}")
        from .. import countermeasures as cm
        problems = cm.unresolved_references(ws.root, changed)                      # T7
        big = cm.oversized_diff(git(ws.root, "diff", "--numstat", f"{base}...HEAD"))  # T10
        if big:
            problems.append(big)
        weak = cm.test_weakening(git(ws.root, "diff", f"{base}...HEAD"))           # T4
        if weak and not spec.get("test_changes_reason"):
            problems += weak + ["if a test change is intended, set spec.test_changes_reason; signers will see it"]
        if problems:
            raise GateError("\n".join(problems))
        r = ws.run(cfg["verify"])
        if r["exit"] != 0:
            raise GateError(f"repository verify command failed (exit {r['exit']}):\n{r['output_tail'][-800:]}")
        return {"tree": head_tree(ws.root), "head": git(ws.root, "rev-parse", "HEAD"), "changed": changed,
                "verify": r, "test_changes": weak, "test_changes_reason": spec.get("test_changes_reason")}

    def finish(self, task, spec, ws, recs):
        from ..core import last
        v = last(recs, "verify")["data"]["pack"]["adapter"]["software"]
        pack = f".lair/tasks/{task}/chain.json"
        diff = [p for p in git(ws.root, "diff", "--name-only", v["head"], "HEAD").splitlines()
                if p and p != pack]
        if diff or not is_clean(ws.root):
            raise GateError(f"changes after verify ({', '.join(diff) or 'uncommitted'}); verify again")
        branch = recs[2]["data"]["adapter"]["software"]["branch"]
        return {"branch": branch, "verified_tree": v["tree"],
                "command": f"git add {pack} && git commit -m 'lair: signed chain' && gh pr create --fill --head {branch}"}
