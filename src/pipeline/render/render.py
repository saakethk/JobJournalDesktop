""" Renders Resume and CoverLetter objects into formatted DOCX documents """

from datetime import date, datetime
from pathlib import Path
from typing import Optional
from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from ..pipeline.models import (
    CoverLetter,
    EducationItem,
    ExpItem,
    Header,
    ProjectItem,
    Resume,
    Section,
    SkillItem,
)


class Renderer:
    """ Converts Resume and CoverLetter objects into styled DOCX documents """

    def __init__(
        self,
        font_name: str = "Calibri",
        font_size_pt: float = 10.5,
        margin_inches: float = 0.6,
    ):
        self.font_name = font_name
        self.font_size_pt = font_size_pt
        self.margin_inches = margin_inches

    def render(
        self,
        content: Resume | CoverLetter,
        output_path: Optional[str | Path] = None,
    ) -> DocxDocument:
        """ Renders a Resume or CoverLetter into a DOCX Document, optionally saving to disk """

        if isinstance(content, Resume):
            doc = self.render_resume(content)
        elif isinstance(content, CoverLetter):
            doc = self.render_cover_letter(content)
        else:
            raise TypeError(f"Unsupported type for rendering: {type(content).__name__}")

        if output_path is not None:
            path = Path(output_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            doc.save(str(path))

        return doc

    def render_resume(self, resume: Resume) -> DocxDocument:
        """ Converts a Resume dataclass into a formatted DOCX Document """

        doc, content_width = self._init_document(self.margin_inches)
        self._add_header(doc, resume.header)

        for section in resume.sections:
            if not section.items:
                continue
            self._add_section_heading(doc, section.title)
            for item in section.items:
                self._add_section_item(doc, item, content_width)

        return doc

    def render_cover_letter(self, cover_letter: CoverLetter) -> DocxDocument:
        """ Converts a CoverLetter dataclass into a formatted DOCX Document """

        doc, _ = self._init_document(max(self.margin_inches, 0.75))
        self._add_header(doc, cover_letter.header)

        paras = (
            cover_letter.paras.paras
            if hasattr(cover_letter.paras, "paras")
            else cover_letter.paras
        )
        for text in paras:
            if not text or not text.strip():
                continue
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(8)
            p.paragraph_format.line_spacing = 1.15
            self._add_run(p, text.strip())

        return doc

    def _init_document(self, margin_inches: float) -> tuple[DocxDocument, float]:
        doc = Document()
        section = doc.sections[0]
        section.top_margin = Inches(margin_inches)
        section.bottom_margin = Inches(margin_inches)
        section.left_margin = Inches(margin_inches)
        section.right_margin = Inches(margin_inches)

        normal_style = doc.styles["Normal"]
        normal_style.font.name = self.font_name
        normal_style.font.size = Pt(self.font_size_pt)

        content_width = section.page_width.inches - (2 * margin_inches)
        return doc, content_width

    def _add_run(
        self,
        paragraph,
        text: str,
        bold: bool = False,
        italic: bool = False,
        size_pt: Optional[float] = None,
        color: Optional[RGBColor] = None,
    ):
        run = paragraph.add_run(text)
        run.bold = bold
        run.italic = italic
        run.font.name = self.font_name
        run.font.size = Pt(size_pt if size_pt is not None else self.font_size_pt)
        if color is not None:
            run.font.color.rgb = color
        return run

    def _add_header(self, doc: DocxDocument, header: Header) -> None:
        name_p = doc.add_paragraph()
        name_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        name_p.paragraph_format.space_before = Pt(0)
        name_p.paragraph_format.space_after = Pt(2)
        self._add_run(name_p, header.name, bold=True, size_pt=18)

        if header.links:
            links_p = doc.add_paragraph()
            links_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            links_p.paragraph_format.space_before = Pt(0)
            links_p.paragraph_format.space_after = Pt(8)
            valid_links = [(label, url) for label, url in header.links.items() if url]
            for idx, (label, url) in enumerate(valid_links):
                if idx > 0:
                    self._add_run(
                        links_p,
                        " | ",
                        size_pt=self.font_size_pt - 1,
                        color=RGBColor(0x44, 0x44, 0x44),
                    )
                self._add_hyperlink(
                    links_p,
                    text=label,
                    url=url,
                    size_pt=self.font_size_pt - 1,
                )

    def _add_hyperlink(
        self,
        paragraph,
        text: str,
        url: str,
        size_pt: Optional[float] = None,
        color: str = "0563C1",
    ) -> None:
        r_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)

        hyperlink = OxmlElement("w:hyperlink")
        hyperlink.set(qn("r:id"), r_id)

        new_run = OxmlElement("w:r")
        r_pr = OxmlElement("w:rPr")

        r_fonts = OxmlElement("w:rFonts")
        r_fonts.set(qn("w:ascii"), self.font_name)
        r_fonts.set(qn("w:hAnsi"), self.font_name)
        r_pr.append(r_fonts)

        sz = OxmlElement("w:sz")
        pt_val = str(int((size_pt if size_pt is not None else self.font_size_pt) * 2))
        sz.set(qn("w:val"), pt_val)
        r_pr.append(sz)

        c = OxmlElement("w:color")
        c.set(qn("w:val"), color)
        r_pr.append(c)

        u = OxmlElement("w:u")
        u.set(qn("w:val"), "single")
        r_pr.append(u)

        new_run.append(r_pr)
        t = OxmlElement("w:t")
        t.text = text
        new_run.append(t)
        hyperlink.append(new_run)
        paragraph._p.append(hyperlink)

    def _add_section_heading(self, doc: DocxDocument, title: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        self._add_run(p, title.upper(), bold=True, size_pt=self.font_size_pt + 1)
        self._add_bottom_border(p)

    def _add_section_item(
        self,
        doc: DocxDocument,
        item: ExpItem | EducationItem | SkillItem | ProjectItem,
        content_width: float,
    ) -> None:
        if isinstance(item, SkillItem):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(2)
            self._add_run(p, f"{item.title}: ", bold=True)
            self._add_run(p, ", ".join(item.items))
            return

        if isinstance(item, EducationItem):
            self._add_split_line(
                doc,
                left_text=item.title,
                right_text=self._format_date_range(item.start_date, item.end_date),
                content_width=content_width,
            )
            if item.degree:
                deg_p = doc.add_paragraph()
                deg_p.paragraph_format.space_before = Pt(0)
                deg_p.paragraph_format.space_after = Pt(2)
                self._add_run(deg_p, item.degree, italic=True)
            if item.relevant_courses:
                courses_p = doc.add_paragraph()
                courses_p.paragraph_format.space_before = Pt(0)
                courses_p.paragraph_format.space_after = Pt(4)
                self._add_run(courses_p, "Relevant Coursework: ", bold=True)
                self._add_run(courses_p, ", ".join(item.relevant_courses))
            return

        if isinstance(item, ExpItem):
            self._add_split_line(
                doc,
                left_text=item.title,
                right_text=self._format_date_range(item.start_date, item.end_date),
                content_width=content_width,
            )
            sub_parts = [part for part in (item.company, item.location) if part]
            if sub_parts:
                sub_p = doc.add_paragraph()
                sub_p.paragraph_format.space_before = Pt(0)
                sub_p.paragraph_format.space_after = Pt(2)
                self._add_run(sub_p, " | ".join(sub_parts), italic=True)
            for bullet in item.bullets:
                bp = doc.add_paragraph(style="List Bullet")
                bp.paragraph_format.space_before = Pt(0)
                bp.paragraph_format.space_after = Pt(2)
                self._add_run(bp, bullet)
            return

        if isinstance(item, ProjectItem):
            title_text = f"{item.title} ({item.link})" if item.link else item.title
            self._add_split_line(
                doc,
                left_text=title_text,
                right_text=self._format_date_range(item.start_date, item.end_date),
                content_width=content_width,
            )
            if item.summary:
                sum_p = doc.add_paragraph()
                sum_p.paragraph_format.space_before = Pt(0)
                sum_p.paragraph_format.space_after = Pt(4)
                self._add_run(sum_p, item.summary)
            return

        raise TypeError(f"Unsupported section item type: {type(item).__name__}")

    def _add_split_line(
        self,
        doc: DocxDocument,
        left_text: str,
        right_text: str,
        content_width: float,
    ) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.keep_with_next = True
        p.paragraph_format.tab_stops.add_tab_stop(
            Inches(content_width), WD_TAB_ALIGNMENT.RIGHT
        )
        self._add_run(p, left_text, bold=True)
        if right_text:
            self._add_run(p, f"\t{right_text}")

    @staticmethod
    def _format_date(value: Optional[datetime | date | str]) -> str:
        if value is None:
            return "Present"
        if isinstance(value, (datetime, date)):
            return value.strftime("%b %Y")
        text = str(value).strip()
        if not text:
            return "Present"
        for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d", "%Y/%m"):
            try:
                return datetime.strptime(text, fmt).strftime("%b %Y")
            except ValueError:
                continue
        return text

    @classmethod
    def _format_date_range(
        cls,
        start: Optional[datetime | date | str],
        end: Optional[datetime | date | str],
    ) -> str:
        start_str = cls._format_date(start) if start else ""
        end_str = cls._format_date(end)
        if start_str and end_str:
            return f"{start_str} - {end_str}"
        return start_str or end_str

    @staticmethod
    def _add_bottom_border(paragraph) -> None:
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = OxmlElement("w:pBdr")
        bottom = OxmlElement("w:bottom")
        bottom.set(qn("w:val"), "single")
        bottom.set(qn("w:sz"), "6")
        bottom.set(qn("w:space"), "2")
        bottom.set(qn("w:color"), "333333")
        p_bdr.append(bottom)
        p_pr.append(p_bdr)
