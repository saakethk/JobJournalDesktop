"""DOCX export using src.pipeline.render.Renderer."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...pipeline.pipeline.models import (
    CoverLetter as PipeCoverLetter,
    EducationItem as PipeEducationItem,
    ExpItem as PipeExpItem,
    Header as PipeHeader,
    ProjectItem as PipeProjectItem,
    Resume as PipeResume,
    Section as PipeSection,
    SkillItem as PipeSkillItem,
)
from ...pipeline.render import Renderer
from ..codecs import cover_letter_from_dict, resume_from_dict, slugify
from ..types import (
    ApplicationRecord,
    CoverLetter,
    DocumentMode,
    EducationItem,
    ExpItem,
    ProjectItem,
    Resume,
    SkillItem,
)

_renderer = Renderer()


def _to_pipeline_resume(res: Resume) -> PipeResume:
    header = PipeHeader(name=res.header.name, links=dict(res.header.links or {}))
    sections: list[PipeSection] = []
    for sec in res.sections:
        items: list[Any] = []
        for item in sec.items:
            if isinstance(item, SkillItem):
                items.append(PipeSkillItem(title=item.title, items=list(item.items)))
            elif isinstance(item, EducationItem):
                items.append(
                    PipeEducationItem(
                        id=item.id,
                        title=item.title,
                        degree=item.degree,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        relevant_courses=list(item.relevant_courses),
                    )
                )
            elif isinstance(item, ExpItem):
                items.append(
                    PipeExpItem(
                        id=item.id,
                        title=item.title,
                        company=item.company,
                        location=item.location,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        bullets=list(item.bullets),
                    )
                )
            elif isinstance(item, ProjectItem):
                items.append(
                    PipeProjectItem(
                        id=item.id,
                        title=item.title,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        summary=item.summary or "",
                        link=item.link or "",
                    )
                )
        sections.append(PipeSection(title=sec.title, items=items))
    return PipeResume(header=header, sections=sections)


def _to_pipeline_cover_letter(cl: CoverLetter) -> PipeCoverLetter:
    return PipeCoverLetter(
        header=PipeHeader(name=cl.header.name, links=dict(cl.header.links or {})),
        paras=list(cl.paras),
    )


def export_docx(
    app: ApplicationRecord,
    mode: DocumentMode,
    output_dir: Path,
    output_path: Path | None = None,
) -> Path:
    if output_path is not None:
        out_path = Path(output_path)
        if out_path.suffix.lower() != ".docx":
            out_path = out_path.with_suffix(".docx")
        out_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
        out_path = output_dir / f"{slugify(app.company, 'company')}_{slugify(app.role, 'role')}_{mode}.docx"
    if mode == "resume":
        if app.resume is None:
            raise ValueError("Generate a resume first before exporting.")
        _renderer.render(_to_pipeline_resume(resume_from_dict(app.resume)), out_path)
    else:
        if app.cover_letter is None:
            raise ValueError("Generate a cover letter first before exporting.")
        _renderer.render(_to_pipeline_cover_letter(cover_letter_from_dict(app.cover_letter)), out_path)
    return out_path
