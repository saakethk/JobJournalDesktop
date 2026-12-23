"""Immutable Pydantic cover letter edit operations; each apply(doc) returns a new validated CoverLetter."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

from ...models import CoverLetter


def _copy_doc(doc: CoverLetter) -> CoverLetter:
    return CoverLetter.model_validate(doc.to_dict())


class UpdateParagraph(BaseModel):
    """Replace a paragraph (0-based index) in the cover letter."""

    index: int
    text: str

    def apply(self, doc: CoverLetter, repo: Any = None) -> CoverLetter:
        out = _copy_doc(doc)
        if not (0 <= self.index < len(out.paras)):
            raise ValueError(f"Paragraph index {self.index} out of range (len={len(out.paras)}).")
        out.paras[self.index] = self.text.strip()
        return CoverLetter.model_validate(out.to_dict())


class InsertParagraph(BaseModel):
    """Insert a new paragraph at the given 0-based index in the cover letter."""

    index: int
    text: str

    def apply(self, doc: CoverLetter, repo: Any = None) -> CoverLetter:
        clean = self.text.strip()
        if not clean:
            raise ValueError("Paragraph text cannot be empty.")
        out = _copy_doc(doc)
        pos = max(0, min(self.index, len(out.paras)))
        out.paras.insert(pos, clean)
        return CoverLetter.model_validate(out.to_dict())


class RemoveParagraph(BaseModel):
    """Remove the paragraph at the given 0-based index from the cover letter."""

    index: int

    def apply(self, doc: CoverLetter, repo: Any = None) -> CoverLetter:
        out = _copy_doc(doc)
        if not (0 <= self.index < len(out.paras)):
            raise ValueError(f"Paragraph index {self.index} out of range (len={len(out.paras)}).")
        out.paras.pop(self.index)
        return CoverLetter.model_validate(out.to_dict())


class ReplaceCoverLetter(BaseModel):
    """Replace the full list of cover letter paragraphs."""

    paragraphs: list[str]

    def apply(self, doc: CoverLetter, repo: Any = None) -> CoverLetter:
        clean = [p.strip() for p in self.paragraphs if str(p).strip()]
        if not clean:
            raise ValueError("Paragraphs cannot be empty.")
        out = _copy_doc(doc)
        out.paras = clean
        return CoverLetter.model_validate(out.to_dict())


LETTER_OPS: list[type[BaseModel]] = [
    UpdateParagraph,
    InsertParagraph,
    RemoveParagraph,
    ReplaceCoverLetter,
]
