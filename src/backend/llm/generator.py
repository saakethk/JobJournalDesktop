"""Job description parsing plus resume and cover letter generation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import re
from typing import Any, Optional

from ...memory.models import ExpDoc as MemExpDoc
from ...pipeline.ingest import Ingest, ParsedJobDesc
from ...pipeline.pipeline.models import (
    EducationItem as PipeEducationItem,
    ExpItem as PipeExpItem,
    ProjectItem as PipeProjectItem,
    Resume as PipeResume,
    SkillItem as PipeSkillItem,
)
from ...pipeline.pipeline.resume import create_header, create_section
from ...pipeline.writer import Writer
from ..codecs import (
    cover_letter_to_dict,
    extract_resume_exp_ids,
    normalize_cover_letter_paras,
    resume_to_dict,
)
from ..storage.applications import ApplicationStore
from ..storage.memory import MemoryStore
from ..types import (
    ApplicationRecord,
    CoverLetter,
    EducationItem,
    ExpItem,
    Header,
    ProgressCallback,
    ProjectItem,
    Resume,
    Section,
    SkillItem,
)
from .client import LLMClient
from .ranker import LLMRanker

def _emit(cb: ProgressCallback, message: str) -> None:
    if cb is not None:
        cb(message)


def _clean_jd_for_llm(raw: str, max_chars: int = 6000) -> str:
    """Collapses excessive whitespace and caps trailing boilerplate for faster LLM parsing."""
    lines = [ln.strip() for ln in (raw or "").splitlines()]
    compact = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return compact[:max_chars]


def _extract_deadline(text: str) -> str:
    patterns = (
        r"(?:deadline|apply\s+by|due\s+date|closes?\s+on)[:\s]+([A-Za-z]+\s+\d{1,2},?\s+\d{4})",
        r"(?:deadline|apply\s+by|due\s+date|closes?\s+on)[:\s]+(\d{4}-\d{2}-\d{2})",
        r"(?:deadline|apply\s+by|due\s+date|closes?\s+on)[:\s]+(\d{1,2}/\d{1,2}/\d{4})",
    )
    for pat in patterns:
        match = re.search(pat, text or "", flags=re.IGNORECASE)
        if not match:
            continue
        raw = match.group(1).strip()
        for fmt in ("%Y-%m-%d", "%B %d, %Y", "%B %d %Y", "%b %d, %Y", "%b %d %Y", "%m/%d/%Y"):
            try:
                return datetime.strptime(raw, fmt).date().isoformat()
            except ValueError:
                continue
    return ""


def _to_backend_resume(res: PipeResume) -> Resume:
    header = Header(name=res.header.name, links=dict(res.header.links or {}))
    sections: list[Section] = []
    for sec in res.sections:
        if sec is None:
            continue
        items: list[Any] = []
        for item in sec.items:
            if isinstance(item, PipeSkillItem):
                items.append(SkillItem(title=item.title, items=list(item.items)))
            elif isinstance(item, PipeEducationItem):
                items.append(
                    EducationItem(
                        id=item.id,
                        title=item.title,
                        degree=item.degree,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        relevant_courses=list(item.relevant_courses),
                    )
                )
            elif isinstance(item, PipeExpItem):
                items.append(
                    ExpItem(
                        id=item.id,
                        title=item.title,
                        company=item.company,
                        location=item.location,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        bullets=list(item.bullets),
                    )
                )
            elif isinstance(item, PipeProjectItem):
                items.append(
                    ProjectItem(
                        id=item.id,
                        title=item.title,
                        start_date=item.start_date,
                        end_date=item.end_date,
                        summary=item.summary or "",
                        link=item.link or "",
                    )
                )
        sections.append(Section(title=sec.title, items=items))
    return Resume(header=header, sections=sections)


class DocumentGenerator:
    """Parses job postings and generates tailored resumes and cover letters."""

    def __init__(self, llm: LLMClient, ranker: LLMRanker):
        self._llm = llm
        self._ranker = ranker
        self._ingest: Optional[Ingest] = None
        self._writer: Optional[Writer] = None

    def reset_clients(self) -> None:
        self._ingest = None
        self._writer = None

    def _get_ingest(self) -> Ingest:
        if self._ingest is None:
            self._ingest = Ingest(self._llm.get_chat_model())
        return self._ingest

    def _get_writer(self) -> Writer:
        if self._writer is None:
            self._writer = Writer(self._llm.get_chat_model())
        return self._writer

    def parse_job_description(
        self,
        text: str,
        on_progress: ProgressCallback = None,
    ) -> tuple[str, str, str, Optional[dict[str, Any]], bool]:
        raw = (text or "").strip()
        if not raw:
            return "", "", "", None, False
        if not self._llm.has_api_key():
            raise RuntimeError("Connect an AI model in Settings before parsing a job posting.")

        deadline = _extract_deadline(raw)
        _emit(on_progress, "Parsing job posting with AI...")
        try:
            parsed: ParsedJobDesc = self._get_ingest().parse(_clean_jd_for_llm(raw))
            return (
                parsed.company.strip(),
                parsed.job_title.strip(),
                deadline,
                parsed.model_dump(),
                True,
            )
        except Exception as exc:
            raise RuntimeError(f"Job posting parsing failed: {exc}") from exc

    def _ensure_parsed_jd(self, app: ApplicationRecord, on_progress: ProgressCallback) -> tuple[ParsedJobDesc, bool]:
        if isinstance(app.parsed_job_desc, dict) and app.parsed_job_desc.get("requirements"):
            try:
                return ParsedJobDesc(**app.parsed_job_desc), True
            except Exception:
                pass
        company, role, _, parsed_dict, used_ai = self.parse_job_description(
            app.job_description or f"{app.role}\n{app.company}",
            on_progress=on_progress,
        )
        if parsed_dict:
            app.parsed_job_desc = parsed_dict
        if company and not app.company:
            app.company = company
        if role and not app.role:
            app.role = role
        if parsed_dict:
            return ParsedJobDesc(**parsed_dict), used_ai
        return ParsedJobDesc(job_title=app.role, company=app.company, requirements=[]), False

    def generate_resume(
        self,
        app: ApplicationRecord,
        mem: MemoryStore,
        store: ApplicationStore,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[Resume, str, bool]:
        if not mem.docs:
            raise ValueError("Your experiences folder is empty. Add experiences before generating a resume.")
        if not self._llm.has_api_key():
            raise RuntimeError("Connect an AI model in Settings before generating a resume.")

        desc, _ = self._ensure_parsed_jd(app, on_progress)
        raw_mem = mem.raw

        writer = self._get_writer()
        _emit(on_progress, "Building header & drafting sections...")
        header = create_header(raw_mem)
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                edu_fut = pool.submit(create_section, name="Education", category="education", desc=desc, mem=raw_mem, ranker=self._ranker, writer=writer, max_courses=10)
                skills_fut = pool.submit(create_section, name="Skills", category="skills", desc=desc, mem=raw_mem, ranker=self._ranker, writer=writer, max_skills=10)
                work_fut = pool.submit(create_section, name="Experience", category="work", desc=desc, mem=raw_mem, ranker=self._ranker, writer=writer, max_bullets=5, max_items=6)
                ecs_fut = pool.submit(create_section, name="Extracurriculars", category="extracurricular", desc=desc, mem=raw_mem, ranker=self._ranker, writer=writer, max_bullets=4, max_items=4)
                edu = edu_fut.result()
                skills = skills_fut.result()
                work = work_fut.result()
                ecs = ecs_fut.result()
            _emit(on_progress, "Summarizing relevant projects...")
            projs = create_section(name="Projects", category="project", desc=desc, mem=raw_mem, ranker=self._ranker, writer=writer, excluded_ids={item.id for item in work.items} if work else set(), max_items=6)
            pipe_resume = PipeResume(
                header=header,
                sections=[s for s in (edu, skills, work, projs, ecs) if s and s.items],
            )
            resume = _to_backend_resume(pipe_resume)
            app.resume = resume_to_dict(resume)
            store.update(app)
            return resume, f"Generated tailored resume for {app.company or app.role}.", True
        except Exception as exc:
            raise RuntimeError(f"Resume generation failed: {exc}") from exc

    def _retrieve_relevant_docs(self, mem: MemoryStore, app: ApplicationRecord, desc: ParsedJobDesc) -> list[MemExpDoc]:
        raw_mem = mem.raw
        exp_ids = extract_resume_exp_ids(app.resume)
        collected: set[str] = set()
        if exp_ids:
            for exp_id in exp_ids:
                if exp_id in raw_mem.docs:
                    collected.add(exp_id)
                for ch in raw_mem.get_children(exp_id):
                    collected.add(ch.id)
        if not collected:
            top_ranked = self._ranker.rank_exps(desc, list(raw_mem.docs.values()), top_k=6)
            collected.update(r.exp.id for r in top_ranked)
        return [raw_mem.docs[eid] for eid in collected if eid in raw_mem.docs]

    def generate_cover_letter(
        self,
        app: ApplicationRecord,
        mem: MemoryStore,
        store: ApplicationStore,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[CoverLetter, str, bool]:
        if not mem.docs:
            raise ValueError("Your experiences folder is empty. Add experiences before generating a cover letter.")
        if not self._llm.has_api_key():
            raise RuntimeError("Connect an AI model in Settings before generating a cover letter.")

        desc, _ = self._ensure_parsed_jd(app, on_progress)
        header_pipe = create_header(mem.raw)
        header = Header(name=header_pipe.name, links=dict(header_pipe.links or {}))
        relevant_docs = self._retrieve_relevant_docs(mem, app, desc)

        _emit(on_progress, "Drafting tailored cover letter...")
        try:
            writer = self._get_writer()
            cl_res = writer.gen_cover_letter(desc, relevant_docs)
            paras = normalize_cover_letter_paras(list(cl_res.paras), header.name)
            cl = CoverLetter(header=header, paras=paras)
            app.cover_letter = cover_letter_to_dict(cl)
            store.update(app)
            return cl, f"Drafted tailored cover letter for {app.company or app.role}.", True
        except Exception as exc:
            raise RuntimeError(f"Cover letter generation failed: {exc}") from exc
