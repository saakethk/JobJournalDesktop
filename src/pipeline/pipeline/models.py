""" Models for sections of a resume """

from ...memory import get_exp_types, ExpTypes
from ..bullets_gen import Bullet

class Section:
    name: str
    type: ExpTypes
    bullets: list[Bullet]

class Header:
    name: str
    links: dict

class Resume:
    header: Header
    sections: list[Section]
