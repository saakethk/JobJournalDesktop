""" Templates for rendering Resume and CoverLetter objects into DOCX documents """

from abc import ABC, abstractmethod
from datetime import date, datetime
from typing import Optional

from docx import Document
from docx.document import Document as DocxDocument
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor

from ..models import (
    CoverLetter,
    EducationItem,
    ExpItem,
    Header,
    ProjectItem,
    Resume,
    SkillItem,
)
from .style import (
    DOC_ACCENT_HEX,
    DOC_BODY_HEX,
    DOC_FONT_NAME,
    DOC_FONT_SIZE_PT,
    DOC_LINK_HEX,
    DOC_MUTED_HEX,
    RESUME_MARGIN_INCHES,
)


class Template(ABC):
    """ Base abstract class for document rendering templates """

    @abstractmethod
    def render_resume(self, resume: Resume) -> DocxDocument:
        """ Converts a Resume into a DOCX Document """

    @abstractmethod
    def render_cover_letter(self, cover_letter: CoverLetter) -> DocxDocument:
        """ Converts a CoverLetter into a DOCX Document """


class DefaultTemplate(Template):
    """ Clean single-column ATS-friendly DOCX template """

    def __init__(
        self,
        font_name: str = DOC_FONT_NAME,
        font_size_pt: float = DOC_FONT_SIZE_PT,
        margin_inches: float = RESUME_MARGIN_INCHES,
        accent_color: str = DOC_ACCENT_HEX,
        muted_color: str = DOC_MUTED_HEX,
        body_color: str = DOC_BODY_HEX,
        link_color: str = DOC_LINK_HEX,
    ):
        self.font_name = font_name
        self.font_size_pt = font_size_pt
        self.margin_inches = margin_inches
        self.accent_hex = accent_color.lstrip("#")
        self.accent_rgb = RGBColor.from_string(self.accent_hex)
        self.muted_rgb = RGBColor.from_string(muted_color.lstrip("#"))
        self.body_hex = body_color.lstrip("#")
        self.body_rgb = RGBColor.from_string(self.body_hex)
        self.link_hex = link_color.lstrip("#")

    def render_resume(self, resume: Resume) -> DocxDocument:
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
        doc, _ = self._init_document(max(self.margin_inches, 0.75))
        self._add_header(doc, cover_letter.header, add_divider=True)

        date_p = self._new_paragraph(doc, space_before=6, space_after=12)
        self._add_run(date_p, datetime.now().strftime("%B %d, %Y"), color=self.muted_rgb)

        paras = (
            cover_letter.paras.paras
            if hasattr(cover_letter.paras, "paras")
            else cover_letter.paras
        )
        for text in paras:
            if not text or not text.strip():
                continue
            p = self._new_paragraph(doc, space_after=10, line_spacing=1.15)
            self._add_run(p, text.strip())

        return doc

    def _init_document(self, margin_inches: float) -> tuple[DocxDocument, float]:
        doc = Document()
        section = doc.sections[0]
        section.top_margin = Inches(margin_inches)
        section.bottom_margin = Inches(margin_inches)
        section.left_margin = Inches(margin_inches)
        section.right_margin = Inches(margin_inches)

        normal = doc.styles["Normal"]
        normal.font.name = self.font_name
        normal.font.size = Pt(self.font_size_pt)
        normal.font.color.rgb = self.body_rgb

        content_width = section.page_width.inches - (2 * margin_inches)
        return doc, content_width

    @staticmethod
    def _new_paragraph(
        doc: DocxDocument,
        *,
        space_before: float = 0,
        space_after: float = 0,
        line_spacing: Optional[float] = None,
        keep_with_next: bool = False,
        align: Optional[WD_ALIGN_PARAGRAPH] = None,
        style: Optional[str] = None,
    ):
        p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
        fmt = p.paragraph_format
        fmt.space_before = Pt(space_before)
        fmt.space_after = Pt(space_after)
        fmt.keep_with_next = keep_with_next
        if line_spacing is not None:
            fmt.line_spacing = line_spacing
        if align is not None:
            p.alignment = align
        return p

    def _add_run(
        self,
        paragraph,
        text: str,
        *,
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
        run.font.color.rgb = color if color is not None else self.body_rgb
        return run

    def _add_split_line(
        self,
        doc: DocxDocument,
        left_text: str,
        right_text: str,
        content_width: float,
        *,
        left_bold: bool = False,
        left_italic: bool = False,
        right_italic: bool = False,
        right_color: Optional[RGBColor] = None,
        space_before: float = 3,
        space_after: float = 1,
        keep_with_next: bool = True,
    ) -> None:
        p = self._new_paragraph(
            doc,
            space_before=space_before,
            space_after=space_after,
            keep_with_next=keep_with_next,
        )
        p.paragraph_format.tab_stops.add_tab_stop(
            Inches(content_width), WD_TAB_ALIGNMENT.RIGHT
        )
        if left_text:
            self._add_run(p, left_text, bold=left_bold, italic=left_italic)
        if right_text:
            self._add_run(p, f"\t{right_text}", italic=right_italic, color=right_color)

    def _add_hyperlink(
        self,
        paragraph,
        text: str,
        url: str,
        size_pt: Optional[float] = None,
        color: Optional[str] = None,
        bold: bool = False,
        underline: bool = True,
    ) -> None:
        r_id = paragraph.part.relate_to(url, RT.HYPERLINK, is_external=True)
        pt_val = str(int((size_pt if size_pt is not None else self.font_size_pt) * 2))

        r_pr = self._oxml("w:rPr")
        r_pr.append(self._oxml("w:rFonts", **{"w:ascii": self.font_name, "w:hAnsi": self.font_name}))
        r_pr.append(self._oxml("w:sz", **{"w:val": pt_val}))
        r_pr.append(self._oxml("w:color", **{"w:val": (color or self.link_hex).lstrip("#")}))
        if bold:
            r_pr.append(self._oxml("w:b"))
        if underline:
            r_pr.append(self._oxml("w:u", **{"w:val": "single"}))

        t = self._oxml("w:t")
        t.text = text

        run = self._oxml("w:r")
        run.append(r_pr)
        run.append(t)

        hyperlink = self._oxml("w:hyperlink", **{"r:id": r_id})
        hyperlink.append(run)
        paragraph._p.append(hyperlink)

    def _add_header(
        self,
        doc: DocxDocument,
        header: Header,
        add_divider: bool = False,
    ) -> None:
        name_p = self._new_paragraph(doc, space_after=2, align=WD_ALIGN_PARAGRAPH.CENTER)
        self._add_run(name_p, header.name, bold=True, size_pt=14, color=self.accent_rgb)

        valid_links = [(label, url) for label, url in (header.links or {}).items() if url]
        if not valid_links:
            if add_divider:
                self._add_bottom_border(name_p, color="CCCCCC", size="4")
            return

        links_p = self._new_paragraph(doc, space_after=6, align=WD_ALIGN_PARAGRAPH.CENTER)
        link_size = self.font_size_pt - 0.5
        for idx, (label, url) in enumerate(valid_links):
            if idx > 0:
                self._add_run(links_p, "  |  ", size_pt=link_size, color=self.muted_rgb)
            self._add_hyperlink(links_p, text=label, url=url, size_pt=link_size)

        if add_divider:
            self._add_bottom_border(links_p, color="CCCCCC", size="4")

    def _add_section_heading(self, doc: DocxDocument, title: str) -> None:
        p = self._new_paragraph(doc, space_before=7, space_after=3, keep_with_next=True)
        self._add_run(
            p,
            title.upper(),
            bold=True,
            size_pt=self.font_size_pt + 1,
            color=self.accent_rgb,
        )
        self._add_bottom_border(p, color=self.accent_hex, size="6")

    def _add_section_item(
        self,
        doc: DocxDocument,
        item: ExpItem | EducationItem | SkillItem | ProjectItem,
        content_width: float,
    ) -> None:
        if isinstance(item, SkillItem):
            self._render_skill(doc, item)
        elif isinstance(item, EducationItem):
            self._render_education(doc, item, content_width)
        elif isinstance(item, ExpItem):
            self._render_experience(doc, item, content_width)
        elif isinstance(item, ProjectItem):
            self._render_project(doc, item, content_width)
        else:
            raise TypeError(f"Unsupported section item type: {type(item).__name__}")

    def _render_skill(self, doc: DocxDocument, item: SkillItem) -> None:
        clean_items = [s for s in item.items if s]
        if not clean_items:
            return
        p = self._new_paragraph(doc, space_after=2, line_spacing=1.08)
        label = item.title.replace("_", " ").title() if "_" in item.title else item.title
        self._add_run(p, f"{label}: ", bold=True)
        self._add_run(p, ", ".join(clean_items))

    def _render_education(
        self, doc: DocxDocument, item: EducationItem, content_width: float
    ) -> None:
        clean_courses = [c for c in item.relevant_courses if c]
        self._add_split_line(
            doc,
            left_text=item.title,
            right_text=self._format_date_range(item.start_date, item.end_date),
            content_width=content_width,
            left_bold=True,
            right_color=self.muted_rgb,
            keep_with_next=bool(item.degree or clean_courses),
        )
        if item.degree:
            deg_p = self._new_paragraph(
                doc, space_after=1.5, keep_with_next=bool(clean_courses)
            )
            self._add_run(deg_p, item.degree, italic=True)
        if clean_courses:
            courses_p = self._new_paragraph(doc, space_after=3, line_spacing=1.08)
            self._add_run(courses_p, "Relevant Coursework: ", bold=True)
            self._add_run(courses_p, ", ".join(clean_courses))

    def _render_experience(
        self, doc: DocxDocument, item: ExpItem, content_width: float
    ) -> None:
        bullets = [b for b in item.bullets if b]
        self._add_split_line(
            doc,
            left_text=item.title,
            right_text=self._format_date_range(item.start_date, item.end_date),
            content_width=content_width,
            left_bold=True,
            right_color=self.muted_rgb,
            keep_with_next=bool(item.company or item.location or bullets),
        )
        if item.company or item.location:
            self._add_split_line(
                doc,
                left_text=item.company or "",
                right_text=item.location or "",
                content_width=content_width,
                left_italic=True,
                right_italic=True,
                right_color=self.muted_rgb,
                space_before=0,
                space_after=2,
                keep_with_next=bool(bullets),
            )
        for bullet in bullets:
            bp = self._new_paragraph(
                doc, space_after=1.5, line_spacing=1.08, style="List Bullet"
            )
            bp.paragraph_format.left_indent = Inches(0.22)
            bp.paragraph_format.first_line_indent = Inches(-0.14)
            self._add_run(bp, bullet)

    def _render_project(
        self, doc: DocxDocument, item: ProjectItem, content_width: float
    ) -> None:
        p = self._new_paragraph(
            doc, space_before=3, space_after=1, keep_with_next=bool(item.summary)
        )
        p.paragraph_format.tab_stops.add_tab_stop(
            Inches(content_width), WD_TAB_ALIGNMENT.RIGHT
        )
        if item.link:
            self._add_hyperlink(p, text=item.title, url=item.link, color=self.body_hex, bold=True)
        else:
            self._add_run(p, item.title, bold=True)
        date_range = self._format_date_range(item.start_date, item.end_date)
        if date_range:
            self._add_run(p, f"\t{date_range}", color=self.muted_rgb)

        if item.summary:
            sum_p = self._new_paragraph(doc, space_after=3, line_spacing=1.08)
            self._add_run(sum_p, item.summary)

    @staticmethod
    def _oxml(tag: str, **attrs: str):
        el = OxmlElement(tag)
        for key, val in attrs.items():
            el.set(qn(key), val)
        return el

    @classmethod
    def _add_bottom_border(
        cls,
        paragraph,
        color: str = "333333",
        size: str = "6",
    ) -> None:
        p_pr = paragraph._p.get_or_add_pPr()
        p_bdr = cls._oxml("w:pBdr")
        p_bdr.append(
            cls._oxml(
                "w:bottom",
                **{"w:val": "single", "w:sz": size, "w:space": "2", "w:color": color},
            )
        )
        p_pr.append(p_bdr)

    @staticmethod
    def _format_date(value: Optional[datetime | date | str]) -> str:
        if not value:
            return "Present"
        if isinstance(value, str):
            try:
                value = datetime.fromisoformat(value.strip())
            except ValueError:
                return value.strip()
        return value.strftime("%b %Y")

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
