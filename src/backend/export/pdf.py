"""HTML-to-PDF rendering using PyMuPDF Story."""

from __future__ import annotations

from datetime import datetime
import html
from pathlib import Path

from ..codecs import (
    cover_letter_from_dict,
    fmt_display_date,
    format_display_link,
    normalize_cover_letter_paras,
    resume_from_dict,
    slugify,
)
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

_PDF_CSS = """
body { font-family: Helvetica, Arial, sans-serif; color: #1C1917; font-size: 9.2pt; line-height: 1.32; }
h1 { font-size: 18pt; margin: 0 0 2pt 0; color: #1C1917; text-align: center; }
.links { font-size: 8.5pt; color: #57534E; margin: 0 0 8pt 0; border-bottom: 1.5pt solid #C25E18; padding-bottom: 5pt; text-align: center; }
h2 { font-size: 10.5pt; color: #1C1917; margin: 9pt 0 3pt 0; border-bottom: 1.2pt solid #C25E18; padding-bottom: 2pt; }
.item-head { margin: 4pt 0 1.5pt 0; font-size: 9.2pt; }
.date { color: #78716C; font-size: 8.3pt; }
.meta { margin: 1pt 0 3pt 0; font-size: 8.7pt; color: #3D342C; }
.skill { margin: 1.5pt 0; font-size: 9pt; }
ul { margin: 1pt 0 3pt 14pt; padding: 0; }
li { margin: 1pt 0; font-size: 8.9pt; }
.cl-date { color: #78716C; font-size: 9pt; margin: 8pt 0 10pt 0; }
.cl-para { font-size: 10pt; line-height: 1.48; margin: 0 0 10pt 0; }
"""


def _render_links_html(links: dict[str, str]) -> str:
    return " &nbsp;|&nbsp; ".join(
        f'<a href="{html.escape(str(v))}" style="color:#57534E;text-decoration:none;">'
        f"{html.escape(format_display_link(str(v)))}</a>"
        for _, v in links.items()
        if v
    )


def render_resume_html(resume: Resume) -> str:
    parts = [
        f"<h1>{html.escape(resume.header.name)}</h1>",
        f'<p class="links">{_render_links_html(resume.header.links)}</p>',
    ]
    for sec in resume.sections:
        if not sec.items:
            continue
        parts.append(f"<h2>{html.escape(sec.title)}</h2>")
        for item in sec.items:
            if isinstance(item, ExpItem):
                date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                loc = f" · {html.escape(item.location)}" if item.location else ""
                parts.append(
                    f'<p class="item-head"><b>{html.escape(item.company)}</b>, {html.escape(item.title)}{loc} '
                    f'<span class="date">{html.escape(date_str)}</span></p>'
                )
                if item.bullets:
                    parts.append("<ul>" + "".join(f"<li>{html.escape(b)}</li>" for b in item.bullets) + "</ul>")
            elif isinstance(item, ProjectItem):
                date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                parts.append(
                    f'<p class="item-head"><b>{html.escape(item.title)}</b> '
                    f'<span class="date">{html.escape(date_str)}</span></p>'
                )
                if item.summary:
                    parts.append(f"<ul><li>{html.escape(item.summary)}</li></ul>")
            elif isinstance(item, EducationItem):
                date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                parts.append(
                    f'<p class="item-head"><b>{html.escape(item.title)}</b>, {html.escape(item.degree)} '
                    f'<span class="date">{html.escape(date_str)}</span></p>'
                )
                if item.relevant_courses:
                    parts.append(
                        f'<p class="meta"><b>Relevant Coursework:</b> {html.escape(", ".join(item.relevant_courses))}</p>'
                    )
            elif isinstance(item, SkillItem):
                parts.append(
                    f'<p class="skill"><b>{html.escape(item.title)}:</b> {html.escape(", ".join(item.items))}</p>'
                )
    return "\n".join(parts)


def render_cover_letter_html(cl: CoverLetter) -> str:
    parts = [
        f"<h1>{html.escape(cl.header.name)}</h1>",
        f'<p class="links">{_render_links_html(cl.header.links)}</p>',
        f'<p class="cl-date">{html.escape(datetime.now().strftime("%B %d, %Y"))}</p>',
    ]
    for para in normalize_cover_letter_paras(list(cl.paras), cl.header.name):
        text = str(para).strip()
        if text:
            parts.append(f'<p class="cl-para">{html.escape(text).replace(chr(10), "<br/>")}</p>')
    return "\n".join(parts)


def write_html_pdf(body_html: str, out_path: Path, margin: float = 36) -> Path:
    import pymupdf

    out_path.parent.mkdir(parents=True, exist_ok=True)
    mediabox = pymupdf.paper_rect("letter")
    where = mediabox + (margin, margin, -margin, -margin)
    story = pymupdf.Story(html=body_html, user_css=_PDF_CSS)
    writer = pymupdf.DocumentWriter(str(out_path))
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()
    return out_path


def export_pdf(app: ApplicationRecord, mode: DocumentMode, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{slugify(app.company, 'company')}_{slugify(app.role, 'role')}_{mode}.pdf"
    if mode == "resume":
        if app.resume is None:
            raise ValueError("Generate a resume first before exporting.")
        write_html_pdf(render_resume_html(resume_from_dict(app.resume)), out_path)
    else:
        if app.cover_letter is None:
            raise ValueError("Generate a cover letter first before exporting.")
        write_html_pdf(render_cover_letter_html(cover_letter_from_dict(app.cover_letter)), out_path)
    return out_path
