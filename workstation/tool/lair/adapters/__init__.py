"""Check adapters, one per project class from the conductor's classification
(conductor SKILL.md §1. Classify the project): software, physical, service (service or creative),
and hybrid, which splits a project into deliverables of the other classes."""
from .base import Adapter
from .physical import Physical
from .service import Service
from .software import Software

ADAPTERS: dict[str, type[Adapter]] = {"software": Software, "physical": Physical, "service": Service}


def get(name: str) -> Adapter:
    if name not in ADAPTERS:
        raise KeyError(f"no adapter for class '{name}' (have: {', '.join(ADAPTERS)}, or hybrid)")
    return ADAPTERS[name]()
