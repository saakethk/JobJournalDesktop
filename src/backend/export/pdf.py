"""HTML-to-PDF rendering matching the backend DOCX template."""

from __future__ import annotations

import html
from datetime import datetime
from pathlib import Path
from typing import Optional

from ..codecs import (
    fmt_display_date,
    normalize_cover_letter_paras,
    slugify,
)
from ..models import (
    ApplicationRecord,
    CoverLetter,
    DocumentMode,
    EducationItem,
    ExpItem,
    ProjectItem,
    Resume,
    SkillItem,
)
from .style import (
    COVER_LETTER_MARGIN_INCHES,
    DOC_LINK_HEX,
    DOC_MUTED_HEX,
    ExportStyle,
)

_MUTED = f"#{DOC_MUTED_HEX}"
_LINK = f"#{DOC_LINK_HEX}"


def _build_pdf_css(style: ExportStyle) -> str:
    accent = style.accent_color
    body = style.body_color
    fs = style.font_size_pt
    font = style.font_name
    h1_pt = round(fs + 5.0, 1)
    h2_pt = round(fs + 1.0, 1)
    links_pt = round(max(fs - 0.5, 6.5), 1)
    return f"""
body {{ font-family: "{font}", Arial, Helvetica, sans-serif; color: {body}; font-size: {fs}pt; line-height: 1.12; }}
h1 {{ font-size: {h1_pt}pt; font-weight: bold; margin: 0 0 2pt 0; color: {accent}; text-align: center; }}
.links {{ font-size: {links_pt}pt; color: {_MUTED}; margin: 0 0 6pt 0; text-align: center; }}
.links-divider {{ font-size: {links_pt}pt; color: {_MUTED}; margin: 0 0 6pt 0; padding-bottom: 3pt; border-bottom: 0.75pt solid #CCCCCC; text-align: center; }}
a.doc-link {{ color: {_LINK}; text-decoration: underline; }}
a.proj-link {{ color: {body}; text-decoration: underline; font-weight: bold; }}
h2 {{ font-size: {h2_pt}pt; font-weight: bold; color: {accent}; margin: 7pt 0 3pt 0; padding-bottom: 2pt; border-bottom: 0.75pt solid {accent}; letter-spacing: 0.2pt; page-break-after: avoid; }}
table.split {{ width: 100%; border-collapse: collapse; margin: 3pt 0 0.5pt 0; page-break-after: avoid; }}
table.split.sub {{ margin: 0 0 2pt 0; }}
table.split td {{ padding: 0; font-size: {fs}pt; vertical-align: baseline; }}
table.split td.right {{ text-align: right; color: {_MUTED}; white-space: nowrap; padding-left: 8pt; }}
.deg {{ font-style: italic; margin: 0 0 1.5pt 0; font-size: {fs}pt; }}
.meta {{ margin: 0 0 3pt 0; font-size: {fs}pt; line-height: 1.08; }}
.skill {{ margin: 0 0 2pt 0; font-size: {fs}pt; line-height: 1.08; }}
.summary {{ margin: 0 0 3pt 0; font-size: {fs}pt; line-height: 1.08; }}
ul {{ margin: 1pt 0 2pt 16pt; padding: 0; }}
li {{ margin: 0 0 1.5pt 0; font-size: {fs}pt; line-height: 1.08; }}
.cl-date {{ color: {_MUTED}; font-size: {fs}pt; margin: 6pt 0 12pt 0; }}
.cl-para {{ font-size: {fs}pt; line-height: 1.15; margin: 0 0 10pt 0; }}
"""


def _format_date_range(start: object, end: object) -> str:
    start_str = fmt_display_date(start) if start else ""
    end_str = fmt_display_date(end) if end else "Present"
    if start_str and end_str:
        return f"{start_str} - {end_str}"
    return start_str or end_str


def _split_row(left_html: str, right_html: str, *, sub: bool = False) -> str:
    cls = "split sub" if sub else "split"
    return (
        f'<table class="{cls}"><tr>'
        f"<td>{left_html}</td>"
        f'<td class="right">{right_html}</td>'
        "</tr></table>"
    )


def _render_links_html(links: dict[str, str]) -> str:
    valid = [(str(label), str(url)) for label, url in (links or {}).items() if url]
    return ' &nbsp;|&nbsp; '.join(
        f'<a class="doc-link" href="{html.escape(url)}">{html.escape(label)}</a>'
        for label, url in valid
    )


def render_resume_html(resume: Resume) -> str:
    parts = [f"<h1>{html.escape(resume.header.name)}</h1>"]
    links_html = _render_links_html(resume.header.links)
    if links_html:
        parts.append(f'<p class="links">{links_html}</p>')

    for sec in resume.sections:
        if not sec.items:
            continue
        parts.append(f"<h2>{html.escape(sec.title.upper())}</h2>")
        for item in sec.items:
            if isinstance(item, SkillItem):
                clean = [s for s in item.items if s]
                if not clean:
                    continue
                label = item.title.replace("_", " ").title() if "_" in item.title else item.title
                parts.append(
                    f'<p class="skill"><b>{html.escape(label)}:</b> {html.escape(", ".join(clean))}</p>'
                )
            elif isinstance(item, EducationItem):
                parts.append(
                    _split_row(
                        f"<b>{html.escape(item.title)}</b>",
                        html.escape(_format_date_range(item.start_date, item.end_date)),
                    )
                )
                if item.degree:
                    parts.append(f'<p class="deg">{html.escape(item.degree)}</p>')
                clean_courses = [c for c in item.relevant_courses if c]
                if clean_courses:
                    parts.append(
                        f'<p class="meta"><b>Relevant Coursework:</b> {html.escape(", ".join(clean_courses))}</p>'
                    )
            elif isinstance(item, ExpItem):
                parts.append(
                    _split_row(
                        f"<b>{html.escape(item.title)}</b>",
                        html.escape(_format_date_range(item.start_date, item.end_date)),
                    )
                )
                if item.company or item.location:
                    parts.append(
                        _split_row(
                            f"<i>{html.escape(item.company or '')}</i>",
                            f"<i>{html.escape(item.location or '')}</i>",
                            sub=True,
                        )
                    )
                bullets = [b for b in item.bullets if b]
                if bullets:
                    parts.append("<ul>" + "".join(f"<li>{html.escape(b)}</li>" for b in bullets) + "</ul>")
            elif isinstance(item, ProjectItem):
                title_html = html.escape(item.title)
                if item.link:
                    left = f'<a class="proj-link" href="{html.escape(item.link)}"><b>{title_html}</b></a>'
                else:
                    left = f"<b>{title_html}</b>"
                parts.append(
                    _split_row(
                        left,
                        html.escape(_format_date_range(item.start_date, item.end_date)),
                    )
                )
                if item.summary:
                    parts.append(f'<p class="summary">{html.escape(item.summary)}</p>')
    return "\n".join(parts)


def render_cover_letter_html(cl: CoverLetter) -> str:
    links_html = _render_links_html(cl.header.links)
    parts = [
        f"<h1>{html.escape(cl.header.name)}</h1>",
        f'<p class="links-divider">{links_html}</p>' if links_html else '<p class="links-divider"></p>',
        f'<p class="cl-date">{html.escape(datetime.now().strftime("%B %d, %Y"))}</p>',
    ]
    for para in normalize_cover_letter_paras(list(cl.paras), cl.header.name):
        text = str(para).strip()
        if text:
            parts.append(f'<p class="cl-para">{html.escape(text).replace(chr(10), "<br/>")}</p>')
    return "\n".join(parts)


def write_html_pdf(
    body_html: str,
    out_path: Path,
    margin: float = 36,
    style: Optional[ExportStyle] = None,
) -> Path:
    import pymupdf

    out_path.parent.mkdir(parents=True, exist_ok=True)
    mediabox = pymupdf.paper_rect("letter")
    where = mediabox + (margin, margin, -margin, -margin)
    story = pymupdf.Story(html=body_html, user_css=_build_pdf_css(style or ExportStyle()))
    writer = pymupdf.DocumentWriter(str(out_path))
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()
    return out_path


def export_pdf(
    app: ApplicationRecord,
    mode: DocumentMode,
    output_dir: Path,
    output_path: Path | None = None,
    style: Optional[ExportStyle] = None,
) -> Path:
    if output_path is not None:
        out_path = Path(output_path)
        if out_path.suffix.lower() != ".pdf":
            out_path = out_path.with_suffix(".pdf")
        out_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
        out_path = output_dir / f"{slugify(app.company, 'company')}_{slugify(app.role, 'role')}_{mode}.pdf"
    cfg = style or ExportStyle()
    if mode == "resume":
        if app.resume is None:
            raise ValueError("Generate a resume first before exporting.")
        write_html_pdf(
            render_resume_html(Resume.model_validate(app.resume)),
            out_path,
            margin=cfg.margin_inches * 72.0,
            style=cfg,
        )
    else:
        if app.cover_letter is None:
            raise ValueError("Generate a cover letter first before exporting.")
        write_html_pdf(
            render_cover_letter_html(CoverLetter.model_validate(app.cover_letter)),
            out_path,
            margin=max(cfg.margin_inches, COVER_LETTER_MARGIN_INCHES) * 72.0,
            style=cfg,
        )
    return out_path
