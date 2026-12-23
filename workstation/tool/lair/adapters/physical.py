from .base import Adapter


class Physical(Adapter):
    """Devices, installations, products made or fitted. Evidence is what was measured and seen;
    simulation and photos of a screen are not readings (conductor guidance/physical.md)."""
    name = "physical"
    allowed = ("measurement", "file", "document", "record", "attestation", "command")
    must_include = (("measurement",), ("file", "attestation"))
