""" Models for sections of a resume """

from dataclasses import dataclass

from ...memory import get_exp_types, ExpTypes
from ..bullets_gen import Bullet

@dataclass
class Section:
    name: str
    type: ExpTypes
    bullets: list[Bullet]

@dataclass
class Header:
    name: str
    links: dict

@dataclass
class Resume:
    header: Header
    sections: list[Section]
