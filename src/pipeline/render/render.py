""" Renders Resume and CoverLetter objects into DOCX documents using a Template """

from pathlib import Path
from typing import Optional

from docx.document import Document as DocxDocument

from ..pipeline.models import CoverLetter, Resume
from .template import DefaultTemplate, Template


class Renderer:
    """ Converts Resume and CoverLetter objects into DOCX documents """

    def __init__(self, template: Optional[Template] = None):
        self.template = template or DefaultTemplate()

    def render(
        self,
        content: Resume | CoverLetter,
        output_path: Optional[str | Path] = None,
    ) -> DocxDocument:
        """ Renders a Resume or CoverLetter into a DOCX Document, optionally saving to disk """

        if isinstance(content, Resume):
            doc = self.template.render_resume(content)
        elif isinstance(content, CoverLetter):
            doc = self.template.render_cover_letter(content)
        else:
            raise TypeError(f"Unsupported type for rendering: {type(content).__name__}")

        if output_path is not None:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            doc.save(str(path))

        return doc
