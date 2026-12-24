"""DOCX export using the shared backend Resume/CoverLetter models."""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from ..codecs import slugify
from ..models import ApplicationRecord, CoverLetter, DocumentMode, Resume
from .style import ExportStyle
from .template import DefaultTemplate


def _build_template(style: Optional[ExportStyle]) -> DefaultTemplate:
    cfg = style or ExportStyle()
    return DefaultTemplate(
        font_name=cfg.font_name,
        font_size_pt=cfg.font_size_pt,
        margin_inches=cfg.margin_inches,
        accent_color=cfg.accent_color,
        body_color=cfg.body_color,
    )


def export_docx(
    app: ApplicationRecord,
    mode: DocumentMode,
    output_dir: Path,
    output_path: Path | None = None,
    style: Optional[ExportStyle] = None,
) -> Path:
    if output_path is not None:
        out_path = Path(output_path)
        if out_path.suffix.lower() != ".docx":
            out_path = out_path.with_suffix(".docx")
        out_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
        out_path = output_dir / f"{slugify(app.company, 'company')}_{slugify(app.role, 'role')}_{mode}.docx"

    template = _build_template(style)
    if mode == "resume":
        if app.resume is None:
            raise ValueError("Generate a resume first before exporting.")
        doc = template.render_resume(Resume.model_validate(app.resume))
    else:
        if app.cover_letter is None:
            raise ValueError("Generate a cover letter first before exporting.")
        doc = template.render_cover_letter(CoverLetter.model_validate(app.cover_letter))
    doc.save(str(out_path))
    return out_path
