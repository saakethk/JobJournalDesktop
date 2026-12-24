"""Tests for DOCX and PDF document exports."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import docx
import pymupdf
from src.backend.api import JobJournalAPI
from src.backend.models import (
    ApplicationRecord,
    CoverLetter,
    EducationItem,
    ExpItem,
    Header,
    ProjectItem,
    Resume,
    Section,
    SkillItem,
)
from src.backend.storage.secrets import SecretStore


class _EmptyKeyring:
    def get_password(self, _s: str, _u: str):
        return None

    def set_password(self, _s: str, _u: str, _p: str) -> None:
        return None

    def delete_password(self, _s: str, _u: str) -> None:
        return None


def _build_sample_app() -> ApplicationRecord:
    resume = Resume(
        header=Header(name="Jane Doe", links={"GitHub": "https://github.com/janedoe"}),
        sections=[
            Section(
                title="Education",
                items=[
                    EducationItem(
                        id="edu_1",
                        title="State University",
                        degree="B.S. Computer Science",
                        start_date="2022-08",
                        end_date="2026-05",
                        relevant_courses=["Algorithms", "Databases"],
                    )
                ],
            ),
            Section(
                title="Skills",
                items=[SkillItem(title="Languages", items=["Python", "SQL"])],
            ),
            Section(
                title="Experience",
                items=[
                    ExpItem(
                        id="exp_1",
                        title="Software Engineer Intern",
                        company="Acme Corp",
                        location="Remote",
                        start_date="2025-05",
                        end_date="2025-08",
                        bullets=["Built low-latency data pipelines reducing runtime by 40%."],
                    )
                ],
            ),
            Section(
                title="Projects",
                items=[
                    ProjectItem(
                        id="proj_1",
                        title="TaskFlow",
                        start_date="2025-01",
                        end_date="2025-04",
                        summary="Desktop task tracker built in Python.",
                        link="https://github.com/janedoe/taskflow",
                    )
                ],
            ),
        ],
    )
    cl = CoverLetter(
        header=Header(name="Jane Doe", links={"Email": "mailto:jane@example.com"}),
        paras=[
            "Dear Hiring Manager,",
            "I am excited to apply for the Software Engineer role at Acme Corp.",
            "Sincerely,\nJane Doe",
        ],
    )
    return ApplicationRecord(
        id="app_exp",
        company="Acme Corp",
        role="Software Engineer",
        resume=resume.to_dict(),
        cover_letter=cl.to_dict(),
    )


def _read_docx_text(path: Path) -> str:
    doc = docx.Document(str(path))
    parts = [p.text for p in doc.paragraphs]
    for table in doc.tables:
        for row in table.rows:
            for cell in row.cells:
                parts.append(cell.text)
    return "\n".join(parts)


def _read_pdf_text(path: Path) -> str:
    with pymupdf.open(str(path)) as pdf:
        return "\n".join(page.get_text() for page in pdf)


class TestExports(unittest.TestCase):
    def _make_api(self, root: Path) -> JobJournalAPI:
        api = JobJournalAPI(
            settings_path=root / "settings.json",
            apps_path=root / "apps.db",
            auth_path=root / "auth.json",
            output_dir=root / "out",
        )
        api.settings_store.secrets = SecretStore(backend=_EmptyKeyring())
        return api

    def test_export_docx_resume_and_cover_letter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            app = _build_sample_app()

            res_path = api.export_docx(app, "resume")
            self.assertTrue(res_path.exists())
            res_text = _read_docx_text(res_path)
            for expected in ("Jane Doe", "State University", "Acme Corp", "TaskFlow", "Python"):
                self.assertIn(expected, res_text)

            cl_path = api.export_docx(app, "cover_letter")
            self.assertTrue(cl_path.exists())
            cl_text = _read_docx_text(cl_path)
            self.assertIn("Dear Hiring Manager", cl_text)
            self.assertIn("Acme Corp", cl_text)

    def test_export_pdf_resume_and_cover_letter(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            app = _build_sample_app()

            res_path = api.export_pdf(app, "resume")
            self.assertTrue(res_path.exists())
            res_text = _read_pdf_text(res_path)
            for expected in ("Jane Doe", "State University", "Acme Corp", "TaskFlow", "Python"):
                self.assertIn(expected, res_text)

            cl_path = api.export_pdf(app, "cover_letter")
            self.assertTrue(cl_path.exists())
            cl_text = _read_pdf_text(cl_path)
            self.assertIn("Dear Hiring Manager", cl_text)
            self.assertIn("Acme Corp", cl_text)

    def test_export_custom_path_appends_extension_and_creates_parents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            app = _build_sample_app()

            docx_out = api.export_docx(app, "resume", output_path=root / "nested" / "my_resume")
            self.assertEqual(docx_out.suffix, ".docx")
            self.assertTrue(docx_out.exists())

            pdf_out = api.export_pdf(app, "resume", output_path=root / "nested" / "my_resume")
            self.assertEqual(pdf_out.suffix, ".pdf")
            self.assertTrue(pdf_out.exists())

    def test_export_raises_when_document_missing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            empty_app = ApplicationRecord(id="app_empty", company="Acme", role="SWE")
            with self.assertRaises(ValueError):
                api.export_docx(empty_app, "resume")
            with self.assertRaises(ValueError):
                api.export_pdf(empty_app, "cover_letter")

    def test_suggested_export_filename_slugifies(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            api = self._make_api(Path(tmp))
            app = ApplicationRecord(id="a1", company="Acme & Co.!", role="ML / AI Intern")
            self.assertEqual(
                api.suggested_export_filename(app, "resume", ".pdf"),
                "acme_co_ml_ai_intern_resume.pdf",
            )

    def test_custom_export_style_persists_validates_and_exports(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            app = _build_sample_app()

            saved = api.save_export_style({
                "font_name": "Georgia",
                "font_size_pt": 10.5,
                "margin_inches": 0.75,
                "accent_color": "2B4C7E",
                "body_color": "#111111",
            })
            self.assertEqual(saved.accent_color, "#2B4C7E")
            self.assertEqual(api.get_export_style().font_name, "Georgia")

            docx_path = api.export_docx(app, "resume")
            pdf_path = api.export_pdf(app, "resume")
            self.assertTrue(docx_path.exists())
            self.assertTrue(pdf_path.exists())
            self.assertIn("Jane Doe", _read_docx_text(docx_path))
            self.assertIn("Jane Doe", _read_pdf_text(pdf_path))

            with self.assertRaises(ValueError):
                api.save_export_style({"accent_color": "not-a-color"})

            reset = api.reset_export_style()
            self.assertEqual(reset.font_name, "Arial")
            self.assertEqual(reset.font_size_pt, 9.0)


if __name__ == "__main__":
    unittest.main()
