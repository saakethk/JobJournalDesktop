""" Submodule to generate bullet points, summaries, ect. from job descriptions and experiences"""

from .models import Bullet, Bullets
from .writer import Writer

__ALL__ = [
    "Bullet",
    "Bullets",
    "Writer"
]