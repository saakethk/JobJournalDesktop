""" Submodule to parse job description and formalize its requirements for later evaluation """

from .models import ParsedJobDesc
from .ingest import Ingest

__ALL__ = [
    "ParsedJobDesc",
    "Ingest"
]