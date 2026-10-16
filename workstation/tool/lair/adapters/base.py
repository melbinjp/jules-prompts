from __future__ import annotations


class Adapter:
    name = "base"
    allowed: tuple[str, ...] = ()
    must_include: tuple[tuple[str, ...], ...] = ()   # each tuple: at least one criterion of these types

    def validate_spec(self, spec: dict, ws) -> None:
        types = {c["evidence"] for c in spec["acceptance"] if c.get("class", self.name) == self.name}
        for group in self.must_include:
            if not types & set(group):
                raise ValueError(f"{self.name} work needs at least one criterion of type {' or '.join(group)}")

    def red_check(self, spec: dict, ws) -> list[dict]:
        """Command criteria must fail before the work. Others have nothing to run yet."""
        out = []
        for c in spec["acceptance"]:
            if c["evidence"] == "command" and c.get("class", self.name) == self.name:
                r = ws.run(c["command"])
                out.append(dict(r, id=c["id"]))
        return out

    def prepare(self, task: str, spec: dict, ws) -> dict:
        return {}

    def pre_verify(self, task: str, spec: dict, ws, recs) -> dict:
        return {}

    def finish(self, task: str, spec: dict, ws, recs) -> dict:
        return {"handover": "record the handover note with the project's operator (conductor templates/handover.md)"}
