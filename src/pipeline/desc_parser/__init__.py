""" Submodule to parse job description and formalize its requirements for later evaluation """

from .models import ParsedJobDesc
from .parser import JobDescParser

__ALL__ = [
    "ParsedJobDesc",
    "JobDescParser"
]