"""Domain-neutral stage machine. State is owned and signed by the lair service.

Main line: intake -> spec -> prepare -> verify -> signoff -> done. Side exits: rework (back from verify,
on a signed rejection or the doer's request) and abort (with a reason).

  intake   the queue item's request (owner-written) and the doer, taken from the queue lease
  spec     class, tier (never below the project's registered tier or the owner's policy floor) and
           criteria; command criteria must fail now
  prepare  a non-doer approves the spec (standard/full); the adapter readies the work (software: branch).
           The doer then works and submits evidence (lair submit)
  verify   every criterion's evidence verifies; the pack (with submissions) is hashed and recorded
  signoff  the tier's number of independent verifiers sign the pack; none did the work or attested
           evidence in it (four eyes)
  done     the adapter's handover

Every record is an in-toto Statement in a DSSE envelope signed by the service key (dsse.py), stored in
the service's SQLite database (store.py). Doer steps need the lease token issued at claim time
(LAIR_LEASE); the doer is whoever holds that lease, never a self-declared name.
"""
from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import adapters, dsse
from . import evidence as ev
from . import paths, policy
from .core_util import (DEFAULT_PROTECTED, GateError, canonical, git, head_tree, is_clean,  # noqa: F401
                        matches_any, run, sha256)
from .store import Store, utc_now

STAGES = ["intake", "spec", "prepare", "verify", "signoff", "done"]
NEXT = {None: {"intake"}, "intake": {"spec", "abort"}, "spec": {"prepare", "abort"},
        "prepare": {"verify", "abort"}, "verify": {"signoff", "rework", "abort"},
        "rework": {"verify", "abort"}, "signoff": {"done"}, "done": set(), "abort": set()}
SIGNOFFS = {"basic": (1, False), "standard": (1, False), "full": (2, True)}  # (count, needs a human)
TIERS = policy.TIERS
TASK_ID = __import__("re").compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
RECORD_TYPE = "https://lair.dev/record/v1"


def check_chain(statements_or_envs: list[dict], public_key: str, task: str | None = None) -> list[dict]:
    """Verify signatures, digests, links and transitions. Returns records (predicate + hash)."""
    recs, prev, stage = [], "0" * 64, None
    for i, env in enumerate(statements_or_envs):
        try:
            st = dsse.open_envelope(env, public_key)
        except dsse.SignatureError as e:
            raise GateError(f"record {i}: {e}")
        body, digest = st["predicate"], st["subject"][0]["digest"]["sha256"]
        if sha256(canonical(body)) != digest or body.get("prev") != prev or body.get("seq") != i:
            raise GateError(f"evidence chain broken at record {i} ({body.get('stage')})")
        if task and body.get("task") != task:
            raise GateError(f"record {i} belongs to task {body.get('task')}")
        if body["stage"] not in NEXT[stage]:
            raise GateError(f"record {i}: '{body['stage']}' cannot follow '{stage}'")
        recs.append(dict(body, hash=digest))
        prev, stage = digest, body["stage"]
    return recs


def last(recs: list[dict], stage: str) -> dict | None:
    return next((r for r in reversed(recs) if r["stage"] == stage), None)


def doers(recs: list[dict]) -> set[str]:
    return {r["by"] for r in recs if r.get("by") and r["by"] != "service"}


def approval_payload(kind: str, task: str, subject: str, signer: str, at: str, **extra) -> dict:
    """The one approval format: spec approval, sign-off and rejection all sign this."""
    return {"kind": kind, "task": task, "subject": subject, "signer": signer, "at": at, **extra}


def is_local(location: str) -> bool:
    return not (location.startswith(("git+", "service:")) or "://" in location)


def project_key(name: str, location: str) -> str:
    """Local folders keep their path-derived key; anything else is keyed by its project name."""
    if is_local(location):
        return sha256(str(Path(location).resolve()).lower())[:16]
    return sha256("project:" + name)[:16]


@dataclass
class Workstation:
    root: Path
    home: Path
    roster_path: Path
    lease: str | None = None
    store: Store = field(default=None, repr=False)
    runner: str = "same-account"
    fixed_key: str | None = None      # projects not at a local path: the key stored at registration

    @classmethod
    def open(cls, root, home=None, roster=None, lease: str | None = None):
        root = Path(root).resolve()
        home = Path(home or paths.home())
        store = Store(home)
        # the nearest registered folder at or above root is the project (a plain folder may sit inside
        # some unrelated git repository); otherwise a git project opens at its top level
        for cand in (root, *root.parents):
            if store.project_by_key(sha256(str(cand).lower())[:16]):
                return cls(cand, home, Path(roster or paths.roster()), lease, store)
        try:
            root = Path(git(root, "rev-parse", "--show-toplevel")).resolve()
        except GateError:
            pass
        return cls(root, home, Path(roster or paths.roster()), lease, store)

    @classmethod
    def for_project(cls, row: dict, home, roster, store: Store, lease: str | None = None):
        """Open a registered project by its row. A local folder is the project itself. A service-held
        project (service:<name>) or a git URL lives in the service's own work folder, so an agent on
        any machine, or none, can carry it out through the service; nothing here needs git unless
        the project's location is a git URL."""
        loc = row["path"]
        if is_local(loc):
            return cls(Path(loc).resolve(), Path(home), Path(roster), lease, store, fixed_key=row["root_key"])
        d = Path(home) / "projects" / row["root_key"]
        d.mkdir(parents=True, exist_ok=True)
        if loc.startswith("git+") and not (d / ".git").exists():
            git(d.parent, "clone", "-q", loc[4:], str(d))
        return cls(d, Path(home), Path(roster), lease, store, fixed_key=row["root_key"])

    @property
    def repo(self) -> Path:
        return self.root

    def run(self, cmd: str) -> dict:
        return run(cmd, self.root)

    def roster(self) -> ev.Roster:
        return ev.Roster.load(self.roster_path)

    def queue(self):
        from .queue import Queue
        return Queue(self.home, self.roster_path, self.store)

    # ---- storage -------------------------------------------------------------------------
    def key(self) -> str:
        return self.fixed_key or sha256(str(self.root).lower())[:16]

    def task_dir(self, task: str) -> Path:
        d = self.home / "tasks" / self.key() / task
        d.mkdir(parents=True, exist_ok=True)
        return d

    def blobs(self) -> Path:
        return self.home / "blobs"

    def project(self) -> dict:
        p = self.store.project_by_key(self.key())
        if not p:
            raise GateError(f"{self.root} is not a registered project; the owner registers it "
                            "(lair queue register) with its class and tier")
        return p

    def active(self) -> str | None:
        p = self.store.project_by_key(self.key())
        return p["active"] if p else None

    def spec_path(self, task: str) -> Path:
        return self.root / ".lair" / "tasks" / task / "spec.json"

    def public_key(self) -> str:
        pub = self.store.public_key()
        declared = self.roster().service.get("public_key")
        if declared and declared != pub:
            raise GateError("this store's service key is not the one in the owner's roster")
        return pub

    def verify_chain(self, task: str) -> list[dict]:
        return check_chain(self.store.envelopes(self.key(), task), self.public_key(), task)

    records = verify_chain

    def stage(self, task: str) -> str | None:
        recs = self.verify_chain(task)
        return recs[-1]["stage"] if recs else None

    def _append(self, task: str, stage: str, data: dict, by: str) -> dict:
        recs = self.verify_chain(task)
        cur = recs[-1]["stage"] if recs else None
        if stage not in NEXT[cur]:
            raise GateError(f"cannot enter '{stage}': task {task} is at '{cur or 'nothing'}'; "
                            f"next is {' or '.join(sorted(NEXT[cur])) or 'nothing (finished)'}")
        body = {"task": task, "root_key": self.key(), "seq": len(recs), "stage": stage, "at": utc_now(),
                "by": by, "prev": recs[-1]["hash"] if recs else "0" * 64, "data": data}
        digest = sha256(canonical(body))
        env = dsse.sign(self.store.private_key(),
                        dsse.statement(f"lair:{self.key()}/{task}", digest, RECORD_TYPE, body))
        self.store.append(self.key(), task, len(recs), stage, digest, env)
        from .countermeasures import checkpoint  # T2: a resumption brief after every transition
        checkpoint(self, task)
        return dict(body, hash=digest)

    def _need(self, task: str, *stages: str) -> list[dict]:
        recs = self.verify_chain(task)
        cur = recs[-1]["stage"] if recs else None
        if cur not in stages:
            raise GateError(f"task {task} must be at '{' or '.join(stages)}' (it is at '{cur or 'nothing'}')")
        return recs

    def _doer(self, task: str) -> str:
        if not self.lease:
            raise GateError("no lease: doer steps need the token from the queue claim (LAIR_LEASE)")
        return self.queue().check_lease(self.lease, task, self.project()["name"])

    def spec_of(self, recs: list[dict]) -> dict:
        return recs[1]["data"]["spec"]

    @staticmethod
    def classes(spec: dict) -> list[str]:
        if spec["class"] == "hybrid":
            return sorted({c["class"] for c in spec["acceptance"]})
        return [spec["class"]]

    def export(self, task: str) -> Path | None:
        """Write the signed chain into the project (.lair/tasks/<id>/chain.json) for CI and handover."""
        out = self.root / ".lair" / "tasks" / task / "chain.json"
        if not self.root.exists():
            return None
        try:
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(json.dumps({"task": task, "root_key": self.key(),
                                       "envelopes": self.store.envelopes(self.key(), task)}, indent=1),
                           encoding="utf-8")
            return out
        except OSError:
            return None

    # ---- transitions ---------------------------------------------------------------------
    def intake(self, task: str) -> dict:
        if not TASK_ID.match(task):
            raise GateError("task id: letters, digits, . _ - only, up to 64 characters")
        proj = self.project()
        doer = self._doer(task)
        if self.active() and self.active() != task:
            raise GateError(f"task {self.active()} is active in this project; one task at a time")
        if self.store.envelopes(self.key(), task):
            raise GateError(f"task {task} already exists")
        item = self.queue().item(task)
        rec = self._append(task, "intake", {"title": item["title"], "request": item["request"], "doer": doer,
                                            "issue": item["issue"], "project": proj["name"],
                                            "request_sha256": sha256(item["request"])}, by=doer)
        self.store.set_active(self.key(), task)
        return rec

    def spec(self, task: str) -> dict:
        doer = self._doer(task)
        self._need(task, "intake")
        p = self.spec_path(task)
        if not p.exists():
            raise GateError(f"write {p.relative_to(self.root)} first (conductor templates/workstation-spec.md)")
        raw = p.read_text(encoding="utf-8")
        spec = json.loads(raw)
        proj, roster = self.project(), self.roster()
        if spec.get("class") not in ("software", "physical", "service", "hybrid"):
            raise GateError("spec.class must be software, physical, service or hybrid")
        if proj["class"] not in (spec["class"], "hybrid"):
            raise GateError(f"the project is registered as {proj['class']}, not {spec['class']}")
        if spec.get("tier") not in SIGNOFFS:
            raise GateError(f"spec.tier must be one of {', '.join(SIGNOFFS)}")
        if not spec.get("acceptance"):
            raise GateError("spec has no acceptance criteria")
        if spec["class"] == "hybrid" and any("class" not in c for c in spec["acceptance"]):
            raise GateError("hybrid specs name the class of every criterion")
        floor = max((policy.floor(roster, c, proj["tier"]) for c in self.classes(spec)), key=TIERS.index)
        if TIERS.index(spec["tier"]) < TIERS.index(floor):
            raise GateError(f"spec.tier {spec['tier']} is below this project's floor '{floor}' "
                            "(set by the queue registration and the owner's policy)")
        from .countermeasures import oversized_spec  # T10
        too_big = oversized_spec(spec)
        if too_big:
            raise GateError(too_big)
        red, problems = [], []
        try:
            for cls in self.classes(spec):
                ad = adapters.get(cls)
                part = dict(spec, acceptance=[c for c in spec["acceptance"] if c.get("class", spec["class"]) == cls])
                for c in part["acceptance"]:
                    ev.validate_criterion(c, ad.allowed)
                ad.validate_spec(part, self)
                problems += policy.check_spec(part, roster, cls)
                red += ad.red_check(part, self)
        except (ev.EvidenceError, ValueError, KeyError) as e:
            raise GateError(str(e))
        if problems:
            raise GateError("the spec breaks the owner's policy:\n- " + "\n- ".join(problems))
        passing = [r["id"] for r in red if r["exit"] == 0]
        if passing:
            raise GateError("these command checks already pass before any work, so they cannot show "
                            f"the work is done: {', '.join(passing)}. Make each fail first.")
        return self._append(task, "spec", {"spec_sha256": sha256(raw), "spec": spec, "tier": spec["tier"],
                                           "red_before": red}, by=doer)

    # ---- approvals (one system: spec approval, sign-off, rejection) ------------------------
    def subject(self, task: str, kind: str) -> tuple[str, list[dict]]:
        if kind == "spec":
            recs = self._need(task, "spec")
            return recs[-1]["data"]["spec_sha256"], recs
        recs = self._need(task, "verify")
        return recs[-1]["data"]["pack_sha256"], recs

    def add_approval(self, task: str, kind: str, signer: str, at: str, signature: str) -> str:
        if kind not in ("spec", "signoff"):
            raise GateError("approval kind is spec or signoff (use lair reject to reject)")
        subject, _ = self.subject(task, kind)
        self.store.put_approval(self.key(), task, kind, subject, signer, at, signature)
        return subject

    def add_signoff(self, task: str, signer: str, at: str, signature: str) -> str:
        return self.add_approval(task, "signoff", signer, at, signature)

    @staticmethod
    def signoff_payload(task: str, pack_sha256: str, signer: str, at: str) -> dict:
        return approval_payload("signoff", task, pack_sha256, signer, at)

    def _approvals(self, task, kind, subject, role, recs, roster, exclude=frozenset()):
        valid, problems = [], []
        from .countermeasures import not_independent  # T9
        for a in self.store.approvals(self.key(), task, kind, subject):
            try:
                check_approval(a, kind, task, subject, role, doers(recs), roster, exclude, not_independent)
                valid.append({k: a[k] for k in ("signer", "at", "signature")})
            except ev.EvidenceError as e:
                problems.append(f"{a['signer']}: {e}")
        return valid, problems

    def prepare(self, task: str) -> dict:
        doer = self._doer(task)
        recs = self._need(task, "spec")
        spec, tier, roster = self.spec_of(recs), recs[1]["data"]["tier"], self.roster()
        approvals = []
        if policy.spec_needs_approval(roster, self.classes(spec), tier):
            approvals, problems = self._approvals(task, "spec", recs[1]["data"]["spec_sha256"],
                                                  "spec-approver", recs, roster)
            if not approvals:
                raise GateError(f"tier {tier} needs the spec approved by someone other than the doer "
                                "(role spec-approver; lair approve --kind spec)" + "".join(f"\n- {p}" for p in problems))
        data = {cls: adapters.get(cls).prepare(task, spec, self) for cls in self.classes(spec)}
        return self._append(task, "prepare", {"adapter": data, "spec_approvals": approvals}, by=doer)

    def submit(self, task: str, sub: dict) -> str:
        self._doer(task)
        recs = self._need(task, "prepare", "rework")
        ids = {c["id"]: c for c in self.spec_of(recs)["acceptance"]}
        c = ids.get(sub["criterion"])
        if not c:
            raise GateError(f"no criterion {sub['criterion']} in the spec")
        if c["evidence"] != sub["evidence"]:
            raise GateError(f"criterion {c['id']} takes '{c['evidence']}' evidence, not '{sub['evidence']}'")
        self.store.put_submission(self.key(), task, c["id"], sub)
        return sha256(canonical(sub))

    def _ctx(self, task: str, doer_set: set[str]):
        class Ctx:
            pass
        x = Ctx()
        x.task, x.doers, x.roster, x.blobs, x.run = task, doer_set, self.roster(), self.blobs(), self.run
        x.doer = sorted(doer_set)[0] if doer_set else ""
        return x

    def verify(self, task: str) -> dict:
        from . import countermeasures as cm  # T6: record each failure; escalate a loop
        try:
            return self._verify(task)
        except GateError as e:
            if "must be at" in str(e) or "lease" in str(e):
                raise
            tree = None
            try:
                tree = head_tree(self.root)
            except GateError:
                pass
            cm.record_failure(self, task, str(e), tree)
            loop = cm.thrashing(cm.failures(self, task))
            if loop:
                cm.escalate(self, task, f"automatic escalation: {loop}. Last failure: {str(e)[:500]}")
                raise GateError(f"{e}\n\nStopped: {loop}. The task is escalated to the owner; "
                                "do not try the same fix again.")
            raise

    def _verify(self, task: str) -> dict:
        doer = self._doer(task)
        recs = self._need(task, "prepare", "rework")
        spec = self.spec_of(recs)
        ds = doers(recs) | {doer}
        adapter_data = {cls: adapters.get(cls).pre_verify(task, spec, self, recs) for cls in self.classes(spec)}
        ctx = self._ctx(task, ds)
        subs = self.store.submissions(self.key(), task)
        results, failures = [], []
        for c in spec["acceptance"]:
            sub = subs.get(c["id"])
            try:
                r = ev.verify(c, sub, ctx)
                r["submission_sha256"] = sha256(canonical(sub)) if sub else None
                results.append(r)
            except ev.EvidenceError as e:
                failures.append(str(e))
        if failures:
            raise GateError("verify failed:\n- " + "\n- ".join(failures))
        pack = {"task": task, "spec_sha256": recs[1]["data"]["spec_sha256"], "tier": recs[1]["data"]["tier"],
                "doers": sorted(ds), "results": results, "submissions": {k: subs[k] for k in sorted(subs)},
                "chain": [r["hash"] for r in recs], "adapter": adapter_data, "runner": self.runner,
                "roster_sha256": self.roster().sha256}
        rec = self._append(task, "verify", {"pack_sha256": sha256(canonical(pack)), "pack": pack}, by=doer)
        self.export(task)
        return rec

    def signoff(self, task: str) -> dict:
        recs = self._need(task, "verify")
        pack = recs[-1]["data"]
        tier = pack["pack"]["tier"]
        need, human = SIGNOFFS[tier]
        roster = self.roster()
        valid, problems = self._approvals(task, "signoff", pack["pack_sha256"], "signoff", recs, roster,
                                          exclude=attesters(pack["pack"]))
        signers = {s["signer"] for s in valid}
        if len(signers) < need:
            raise GateError(f"tier {tier} needs {need} independent sign-off(s); have {len(signers)}"
                            + "".join(f"\n- {p}" for p in problems))
        if human and not any(roster.verifiers[s].get("kind") == "human" for s in signers):
            raise GateError("tier full needs at least one human sign-off")
        rec = self._append(task, "signoff", {"signers": sorted(signers), "pack_sha256": pack["pack_sha256"],
                                             "signoffs": valid}, by="service")
        self.export(task)
        return rec

    def reject(self, task: str, signer: str, at: str, reason: str, signature: str) -> dict:
        """A verifier rejects the pack: the task goes back to rework with the signed reason (nonconformance)."""
        recs = self._need(task, "verify")
        subject, roster = recs[-1]["data"]["pack_sha256"], self.roster()
        from .countermeasures import not_independent
        try:
            check_approval({"signer": signer, "at": at, "signature": signature, "reason": reason}, "reject",
                           task, subject, "signoff", doers(recs), roster, frozenset(), not_independent)
        except ev.EvidenceError as e:
            raise GateError(f"rejection not accepted: {e}")
        return self._append(task, "rework", {"reason": reason, "rejected_by": signer, "at_signed": at,
                                             "signature": signature, "pack_sha256": subject}, by="service")

    def rework(self, task: str, reason: str) -> dict:
        doer = self._doer(task)
        self._need(task, "verify")
        if len(reason.strip()) < 20:
            raise GateError("say what is wrong and what you will change (20+ characters)")
        return self._append(task, "rework", {"reason": reason, "requested_by": doer}, by=doer)

    def abort(self, task: str, reason: str) -> dict:
        doer = self._doer(task)
        if len(reason.strip()) < 20:
            raise GateError("an abort needs a reason (20+ characters)")
        rec = self._append(task, "abort", {"reason": reason}, by=doer)
        self.store.set_active(self.key(), None)
        self.queue().set_state(task, "aborted", reason)
        return rec

    def done(self, task: str) -> dict:
        doer = self._doer(task)
        recs = self._need(task, "signoff")
        spec = self.spec_of(recs)
        data = {cls: adapters.get(cls).finish(task, spec, self, recs) for cls in self.classes(spec)}
        rec = self._append(task, "done", {"adapter": data}, by=doer)
        self.store.set_active(self.key(), None)
        self.queue().set_state(task, "done")
        self.export(task)
        return rec


def attesters(pack: dict) -> set[str]:
    out = set()
    for r in pack.get("results", []):
        out |= {r[k] for k in ("attested_by", "approved_by", "read_by") if r.get(k)}
    return out


def check_approval(a, kind, task, subject, role, doer_set, roster, exclude, not_independent):
    for d in doer_set:
        why = not_independent(a["signer"], d, roster)
        if why:
            raise ev.EvidenceError(why.replace("verify their own work", f"approve ({kind}) their own work"))
    if a["signer"] in exclude:
        raise ev.EvidenceError("attested evidence in this pack, so cannot also sign it off (four eyes)")
    if role not in roster.verifiers.get(a["signer"], {}).get("roles", []):
        raise ev.EvidenceError(f"does not hold the '{role}' role")
    extra = {"reason": a["reason"]} if kind == "reject" else {}
    roster.check_signature(a["signer"], approval_payload(kind, task, subject, a["signer"], a["at"], **extra),
                           a["signature"])
