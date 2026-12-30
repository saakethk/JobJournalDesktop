"""Plain section-building and JD-parsing functions using LLMClient."""

from __future__ import annotations

import re
from datetime import date, datetime
from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from ..models import EducationItem, ExpItem, Header, ProjectItem, Section, SkillItem
from .client import LLMClient, load_prompt
from .ranker import LLMRanker
from .schemas import Bullet, BulletsOutput, ParsedJobDesc, SummaryOutput


def clean_jd_for_llm(raw: str, max_chars: int = 6000) -> str:
    """Collapses excessive whitespace and caps trailing boilerplate for faster parsing."""
    lines = [ln.strip() for ln in (raw or "").splitlines()]
    compact = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    return compact[:max_chars]


def extract_deadline(text: str) -> str:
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


def parse_job_description(llm: LLMClient, text: str) -> tuple[str, str, str, ParsedJobDesc]:
    """Parses a raw job posting into (company, role, deadline, ParsedJobDesc)."""
    raw = (text or "").strip()
    deadline = extract_deadline(raw)
    messages = [
        SystemMessage(content=load_prompt("job_desc")),
        HumanMessage(content=clean_jd_for_llm(raw)),
    ]
    parsed = llm.structured(ParsedJobDesc, messages, step="parse_job_desc")
    return parsed.company.strip(), parsed.job_title.strip(), deadline, parsed


def gen_bullets(
    llm: LLMClient,
    desc: ParsedJobDesc,
    exp: Any,
    *,
    context: Optional[str] = None,
) -> BulletsOutput:
    job_reqs = "\n".join(desc.requirements)
    exp_context = context if context is not None else exp.content
    messages = [
        SystemMessage(content=load_prompt("bullet_gen")),
        HumanMessage(
            content=(
                f"Target Role: {desc.job_title or 'Not specified'}\n"
                f"Company: {desc.company or 'Not specified'}\n"
                f"Job Reqs:\n{job_reqs}\n\n"
                f"Experience Context:\n{exp_context}"
            )
        ),
    ]
    return llm.structured(BulletsOutput, messages, step="gen_bullets")


def gen_summary(
    llm: LLMClient,
    desc: ParsedJobDesc,
    exp: Any,
    *,
    avoid_openings: Optional[list[str]] = None,
) -> SummaryOutput:
    job_reqs = "\n".join(desc.requirements)
    avoid_line = ""
    if avoid_openings:
        unique = list(dict.fromkeys(w for w in avoid_openings if w))
        if unique:
            avoid_line = f"\nAvoid opening with: {', '.join(unique)}"
    messages = [
        SystemMessage(content=load_prompt("summary_gen")),
        HumanMessage(
            content=(
                f"Target Role: {desc.job_title or 'Not specified'}\n"
                f"Company: {desc.company or 'Not specified'}\n"
                f"Project Title: {exp.metadata.title}\n"
                f"Job Reqs:\n{job_reqs}{avoid_line}\n\n"
                f"Experience Context:\n{exp.content}"
            )
        ),
    ]
    return llm.structured(SummaryOutput, messages, step="gen_summary")


def _parse_sort_date(value: Optional[datetime | date | str], is_end: bool = False) -> datetime:
    if value is None:
        return datetime.max if is_end else datetime.min
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, datetime.min.time())
    text = str(value).strip()
    if not text or (is_end and text.lower() == "present"):
        return datetime.max if is_end else datetime.min
    for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d", "%Y/%m"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return datetime.min


def sort_by_date_desc(items: list[Any]) -> list[Any]:
    return sorted(
        items,
        key=lambda item: (
            _parse_sort_date(getattr(item, "end_date", None), is_end=True),
            _parse_sort_date(getattr(item, "start_date", None), is_end=False),
        ),
        reverse=True,
    )


def build_header(raw_mem: Any) -> Header:
    profile = raw_mem.get_reserved("profile")
    first = str(profile.get("first_name", "")).strip()
    last = str(profile.get("last_name", "")).strip()
    links = {str(k): str(v) for k, v in raw_mem.get_reserved("links").items() if k != "type"}
    return Header(name=f"{first} {last}".strip(), links=links)


def build_skills(
    desc: ParsedJobDesc,
    raw_mem: Any,
    ranker: LLMRanker,
    *,
    max_skills: int = 10,
) -> Optional[Section]:
    if max_skills <= 0:
        return None
    items = [
        SkillItem(
            title=name,
            items=[r.skill for r in ranker.rank_skills(desc, list(vals))[:max_skills]],
        )
        for name, vals in raw_mem.get_reserved("skills").items()
        if name != "type" and isinstance(vals, list)
    ]
    return Section(title="Skills", items=items) if items else None


def build_education(
    desc: ParsedJobDesc,
    raw_mem: Any,
    ranker: LLMRanker,
    *,
    max_courses: int = 10,
) -> Optional[Section]:
    items: list[EducationItem] = []
    for ranked in ranker.rank_exps(desc, raw_mem.get_category("education")):
        exp = ranked.exp
        courses = [
            c.exp.metadata.title
            for c in ranker.rank_exps(desc, raw_mem.get_children(exp.id))[:max_courses]
        ]
        items.append(
            EducationItem(
                id=exp.id,
                title=exp.metadata.title,
                degree=exp.metadata.degree or "",
                start_date=str(exp.metadata.start_date or ""),
                end_date=str(exp.metadata.end_date or "Present"),
                relevant_courses=courses,
            )
        )
    items = sort_by_date_desc(items)
    return Section(title="Education", items=items) if items else None


def _format_exp_context(exp: Any, *, heading: str = "") -> str:
    meta = getattr(exp, "metadata", None)
    title = str(getattr(meta, "title", "") or "").strip()
    company = str(getattr(meta, "company", "") or "").strip()
    exp_type = str(getattr(meta, "type", "") or "").strip()
    label = " — ".join(p for p in (title, company) if p) or str(getattr(exp, "id", ""))
    if exp_type:
        label = f"{label} ({exp_type})"
    body = str(getattr(exp, "content", "") or "").strip()
    prefix = f"{heading}{label}" if heading else label
    return f"{prefix}\n{body}" if body else prefix


def _build_combined_exp_context(raw_mem: Any, root_exp: Any) -> str:
    sections: list[str] = []
    visited: set[str] = set()

    def _walk(node: Any, depth: int) -> None:
        node_id = getattr(node, "id", None)
        if node_id is not None:
            if node_id in visited:
                return
            visited.add(node_id)
        if depth == 0:
            sections.append(_format_exp_context(node, heading="Primary Experience: "))
        else:
            indent = "  " * (depth - 1)
            sections.append(_format_exp_context(node, heading=f"{indent}Sub-experience: "))
        for child in raw_mem.get_children(node.id):
            _walk(child, depth + 1)

    _walk(root_exp, 0)
    return "\n\n".join(sections)


def _collect_bullets(llm: LLMClient, desc: ParsedJobDesc, raw_mem: Any, root_exp: Any) -> list[Bullet]:
    context = _build_combined_exp_context(raw_mem, root_exp)
    return list(gen_bullets(llm, desc, root_exp, context=context).bullets)


def build_exp_section(
    title: str,
    category: str,
    desc: ParsedJobDesc,
    raw_mem: Any,
    llm: LLMClient,
    ranker: LLMRanker,
    *,
    max_bullets: int = 5,
    max_items: int = 6,
) -> Optional[Section]:
    items: list[ExpItem] = []
    for ranked in ranker.rank_exps(desc, raw_mem.get_category(category))[:max_items]:
        exp = ranked.exp
        all_bullets = _collect_bullets(llm, desc, raw_mem, exp)
        top_bullets = [
            b.bullet.bullet for b in ranker.rank_bullets(desc, all_bullets)[:max_bullets]
        ]
        items.append(
            ExpItem(
                id=exp.id,
                title=exp.metadata.title,
                company=exp.metadata.company or "",
                location=exp.metadata.location or "",
                start_date=str(exp.metadata.start_date or ""),
                end_date=str(exp.metadata.end_date or "Present"),
                bullets=top_bullets,
            )
        )
    items = sort_by_date_desc(items)
    return Section(title=title, items=items) if items else None


def _is_excluded(raw_mem: Any, exp_id: str, excluded_ids: set[str]) -> bool:
    if exp_id in excluded_ids:
        return True
    curr = raw_mem.get_parent(exp_id)
    while curr is not None:
        if curr.id in excluded_ids:
            return True
        curr = raw_mem.get_parent(curr.id)
    return False


def build_projects(
    desc: ParsedJobDesc,
    raw_mem: Any,
    llm: LLMClient,
    ranker: LLMRanker,
    *,
    excluded_ids: set[str],
    max_items: int = 4,
) -> Optional[Section]:
    if max_items <= 0:
        return None
    items: list[ProjectItem] = []
    used_openings: list[str] = []
    for ranked in ranker.rank_exps(desc, raw_mem.get_category("project")):
        exp = ranked.exp
        if _is_excluded(raw_mem, exp.id, excluded_ids):
            continue
        summary = gen_summary(llm, desc, exp, avoid_openings=used_openings).summary
        first_word = summary.strip().split(" ", 1)[0].strip(".,:;\"'()") if summary.strip() else ""
        if first_word:
            used_openings.append(first_word)
        items.append(
            ProjectItem(
                id=exp.id,
                title=exp.metadata.title,
                start_date=str(exp.metadata.start_date or ""),
                end_date=str(exp.metadata.end_date or "Present"),
                summary=summary,
                link=str(exp.metadata.link or ""),
            )
        )
        if len(items) >= max_items:
            break
    items = sort_by_date_desc(items)
    return Section(title="Projects", items=items) if items else None
