""" Submodule to make rendering the final documents (ex. Resume, CoverLetter) """

from .render import Renderer
from .template import DefaultTemplate, Template

__all__ = ["Renderer", "Template", "DefaultTemplate"]



