""" Submodule to generate bullet points from job descriptions and experiences"""

from .models import Bullet, Bullets
from .generator import Writer

__ALL__ = [
    "Bullet",
    "Bullets",
    "Writer"
]