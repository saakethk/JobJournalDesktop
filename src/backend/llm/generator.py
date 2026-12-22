"""Job description parsing plus resume and cover letter generation."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import logging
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
from ...pipeline.pipeline.resume import create_header, create_section, sort_by_date_desc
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

logger = logging.getLogger(__name__)


def _emit(cb: ProgressCallback, message: str) -> None:
    if cb is not None:
        cb(message)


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

    @staticmethod
    def _heuristic_parse_jd(text: str) -> tuple[str, str, str, ParsedJobDesc]:
        lines = [ln.strip() for ln in (text or "").splitlines() if ln.strip()]
        role = ""
        company = ""
        for ln in lines[:10]:
            m = re.match(r"^(?:job\s*title|role|position)\s*:\s*(.+)$", ln, flags=re.IGNORECASE)
            if m and not role:
                role = m.group(1).strip()
            m = re.match(r"^(?:company|organization|employer)\s*:\s*(.+)$", ln, flags=re.IGNORECASE)
            if m and not company:
                company = m.group(1).strip()
        if not role and lines:
            role = lines[0][:80]
        if not company and len(lines) >= 2:
            company = lines[1][:80]

        reqs: list[str] = []
        for ln in lines:
            cleaned = re.sub(r"^[-*•\d.)]+\s*", "", ln).strip()
            if 20 <= len(cleaned) <= 220:
                reqs.append(cleaned)
            if len(reqs) >= 12:
                break
        parsed = ParsedJobDesc(job_title=role or "Software Engineer", company=company or "", requirements=reqs)
        return company, role, _extract_deadline(text), parsed

    def parse_job_description(
        self,
        text: str,
        on_progress: ProgressCallback = None,
    ) -> tuple[str, str, str, Optional[dict[str, Any]], bool]:
        raw = (text or "").strip()
        if not raw:
            return "", "", "", None, False

        deadline = _extract_deadline(raw)
        if self._llm.has_api_key():
            _emit(on_progress, "Parsing job posting with AI...")
            try:
                parsed: ParsedJobDesc = self._get_ingest().parse(raw)
                return (
                    parsed.company.strip(),
                    parsed.job_title.strip(),
                    deadline,
                    parsed.model_dump(),
                    True,
                )
            except Exception as exc:
                logger.warning("AI job description parse failed, using heuristic: %s", exc)

        _emit(on_progress, "Extracting job details...")
        company, role, deadline_h, parsed_h = self._heuristic_parse_jd(raw)
        return company, role, deadline_h, parsed_h.model_dump(), False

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

    def _build_heuristic_resume(self, mem: MemoryStore, desc: ParsedJobDesc) -> Resume:
        raw_mem = mem.raw
        header_pipe = create_header(raw_mem)
        header = Header(name=header_pipe.name, links=dict(header_pipe.links or {}))

        def _bullets_from_md(text: str, limit: int = 4) -> list[str]:
            lines = []
            for ln in text.splitlines():
                clean = ln.strip()
                if not clean or clean.startswith("#") or clean.startswith("!["):
                    continue
                clean = re.sub(r"^[-*•]\s+", "", clean)
                clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
                clean = re.sub(r"[*_`]+", "", clean).strip()
                if len(clean) >= 18:
                    lines.append(clean)
            return lines[:limit]

        edu_items = [
            EducationItem(
                id=r.exp.id,
                title=r.exp.metadata.title,
                degree=getattr(r.exp.metadata, "degree", ""),
                start_date=r.exp.metadata.start_date,
                end_date=r.exp.metadata.end_date,
                relevant_courses=[
                    c.exp.metadata.title
                    for c in self._ranker.rank_exps(desc, raw_mem.get_children(r.exp.id), top_k=10)
                ],
            )
            for r in self._ranker.rank_exps(desc, raw_mem.get_category("education"))
        ]

        skills_dict = raw_mem.get_reserved("skills") if "skills.json" in raw_mem.reserved_file_info else {}
        skill_items = [
            SkillItem(
                title=name,
                items=[s.skill for s in self._ranker.rank_skills(desc, vals, top_k=10)],
            )
            for name, vals in skills_dict.items()
            if name != "type" and isinstance(vals, list)
        ]

        work_items = [
            ExpItem(
                id=r.exp.id,
                title=r.exp.metadata.title,
                company=getattr(r.exp.metadata, "company", ""),
                location=getattr(r.exp.metadata, "location", ""),
                start_date=r.exp.metadata.start_date,
                end_date=r.exp.metadata.end_date,
                bullets=_bullets_from_md(r.exp.content, limit=4),
            )
            for r in self._ranker.rank_exps(desc, raw_mem.get_category("work"))[:4]
        ]

        excluded = {item.id for item in work_items}
        proj_items = []
        for r in self._ranker.rank_exps(desc, raw_mem.get_category("project")):
            parent = raw_mem.get_parent(r.exp.id)
            if r.exp.id in excluded or (parent and parent.id in excluded):
                continue
            bullets = _bullets_from_md(r.exp.content, limit=1)
            proj_items.append(
                ProjectItem(
                    id=r.exp.id,
                    title=r.exp.metadata.title,
                    start_date=r.exp.metadata.start_date,
                    end_date=r.exp.metadata.end_date,
                    summary=bullets[0] if bullets else "",
                    link=getattr(r.exp.metadata, "link", "") or "",
                )
            )
            if len(proj_items) >= 4:
                break

        ec_items = [
            ExpItem(
                id=r.exp.id,
                title=r.exp.metadata.title,
                company=getattr(r.exp.metadata, "company", ""),
                location=getattr(r.exp.metadata, "location", ""),
                start_date=r.exp.metadata.start_date,
                end_date=r.exp.metadata.end_date,
                bullets=_bullets_from_md(r.exp.content, limit=3),
            )
            for r in self._ranker.rank_exps(desc, raw_mem.get_category("extracurricular"))[:3]
        ]

        sections = [
            Section("Education", sort_by_date_desc(edu_items)),
            Section("Skills", skill_items),
            Section("Experience", sort_by_date_desc(work_items)),
            Section("Projects", sort_by_date_desc(proj_items)),
            Section("Extracurriculars", sort_by_date_desc(ec_items)),
        ]
        return Resume(header=header, sections=[s for s in sections if s.items])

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

        desc, _ = self._ensure_parsed_jd(app, on_progress)
        raw_mem = mem.raw

        if use_ai and self._llm.has_api_key():
            try:
                writer = self._get_writer()
                _emit(on_progress, "Building header & drafting sections in parallel...")
                header = create_header(raw_mem)
                with ThreadPoolExecutor(max_workers=4) as pool:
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
                logger.warning("AI resume generation failed, falling back to heuristic: %s", exc)
                _emit(on_progress, "AI unavailable — building draft from experiences...")

        _emit(on_progress, "Building resume draft from experiences...")
        resume = self._build_heuristic_resume(mem, desc)
        app.resume = resume_to_dict(resume)
        store.update(app)
        return resume, "Generated draft resume from your experiences.", False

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

        desc, _ = self._ensure_parsed_jd(app, on_progress)
        header_pipe = create_header(mem.raw)
        header = Header(name=header_pipe.name, links=dict(header_pipe.links or {}))
        relevant_docs = self._retrieve_relevant_docs(mem, app, desc)

        if use_ai and self._llm.has_api_key():
            try:
                _emit(on_progress, "Drafting tailored cover letter...")
                writer = self._get_writer()
                cl_res = writer.gen_cover_letter(desc, relevant_docs)
                paras = normalize_cover_letter_paras(list(cl_res.paras), header.name)
                cl = CoverLetter(header=header, paras=paras)
                app.cover_letter = cover_letter_to_dict(cl)
                store.update(app)
                return cl, f"Drafted tailored cover letter for {app.company or app.role}.", True
            except Exception as exc:
                logger.warning("AI cover letter generation failed, falling back to draft: %s", exc)

        _emit(on_progress, "Drafting cover letter from your experiences...")
        highlights = [d.metadata.title for d in relevant_docs[:3] if d.metadata.title]
        highlight_str = ", ".join(highlights) if highlights else "my technical background"
        company = app.company or "your team"
        role = app.role or "this role"
        paras = [
            f"Dear Hiring Team at {company},",
            f"I am excited to apply for the {role} position at {company}. My hands-on experience across {highlight_str} has prepared me to contribute immediately while continuing to grow with your team.",
            f"Across my work and projects, I have focused on turning complex technical problems into practical, reliable outcomes. I would welcome the opportunity to bring that rigor and curiosity to {company}.",
            "Thank you for your time and consideration. I look forward to discussing how my background aligns with your team's goals.",
            f"Sincerely,\n{header.name}",
        ]
        cl = CoverLetter(header=header, paras=paras)
        app.cover_letter = cover_letter_to_dict(cl)
        store.update(app)
        return cl, "Generated draft cover letter from your experiences.", False
