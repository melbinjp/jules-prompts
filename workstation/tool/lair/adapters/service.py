from .base import Adapter


class Service(Adapter):
    """Events, films, documents, training, delivered services, research and business work.
    Delivery is observed and recorded (conductor guidance/service.md §Observed delivery)."""
    name = "service"
    allowed = ("record", "document", "file", "attestation", "measurement", "command")
    must_include = (("record", "document", "file"), ("attestation", "document"))
