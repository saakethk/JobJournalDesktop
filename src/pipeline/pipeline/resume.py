""" Defines functions for generating a resume """

from __future__ import annotations

from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Optional

from ...memory import Memory, ExpDoc
from ..writer import Writer, Bullet
from ..ingest import ParsedJobDesc
if TYPE_CHECKING:
    from ..ranker import Ranker
from .models import (
    Header, Section,
    SkillItem, EducationItem,
    ExpItem, ProjectItem
)

def truncate_list(given: list[Any], max_size: int) -> list[Any]:
    return given[:max_size] if len(given) > max_size else given

def process_list(given: list[Any], key: str, max_size: int) -> list[str]:
    # truncate list and unpack item to return just str
    return [getattr(item, key, None) for item in truncate_list(given, max_size)]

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

def create_header(mem: Memory) -> Header:
    # creates header for resume

    profile = mem.get_reserved("profile")
    return Header(name=f"{profile['first_name']} {profile['last_name']}",
                  links={key: val for key, val in mem.get_reserved("links").items() if key != "type"})

def create_section(name: str, category: str, desc: ParsedJobDesc, mem: Memory, ranker: Ranker, writer: Writer, max_items: int = 100, **kwargs) -> Optional[Section]:
    # creates general section for resume

    def _create_skills(max_skills: int) -> list[SkillItem]:
        return [
            SkillItem(
                title=skill_list_name, 
                items=process_list(
                    # rank the skills by relevance to job description
                    given=ranker.rank_skills(desc, skill_list_items), 
                    key="skill", 
                    max_size=max_skills)
            ) for skill_list_name, skill_list_items in mem.get_reserved("skills").items() if skill_list_name != "type"
        ]

    def _create_education(max_courses: int) -> list[EducationItem]:
        return [
            EducationItem(
                id=item.exp.id,
                title=item.exp.metadata.title,
                degree=item.exp.metadata.degree,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                relevant_courses=process_list(
                    # ranks the courses by relevance to job description
                    given=[course.exp.metadata for course in ranker.rank_exps(desc, mem.get_children(item.exp.id))],
                    key="title",
                    max_size=max_courses)
            ) for item in ranker.rank_exps(desc, mem.get_category("education"))
        ]

    def _create_work(max_bullets: int) -> list[ExpItem]:

        def __get_bullets(item: ExpDoc) -> list[Bullet]:
            # gets all the bullets for this experience and its nested ones

            bullets: list[Bullet] = []
            stack: list[ExpDoc] = [item]

            while len(stack) > 0:
                bullets.extend(writer.gen_bullets(desc, (l := stack.pop())).bullets)
                stack.extend(mem.get_children(l.id))

            return bullets

        return [
            ExpItem(
                id=item.exp.id,
                title=item.exp.metadata.title,
                company=item.exp.metadata.company,
                location=item.exp.metadata.location,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                bullets=process_list(
                    given=[bullet_item.bullet for bullet_item in ranker.rank_bullets(desc, __get_bullets(item.exp))],
                    key="bullet",
                    max_size=max_bullets)
            ) for item in ranker.rank_exps(desc, mem.get_category(category))
        ]

    def _create_project(excluded_ids: set) -> list[ProjectItem]:

        def __is_excluded(exp_id: str) -> bool:

            if exp_id in excluded_ids:
                return True
            
            curr = mem.get_parent(exp_id)
            while curr is not None:
                if curr.id in excluded_ids:
                    return True
                curr = mem.get_parent(curr.id)

            return False

        return [
            ProjectItem(
                id=item.exp.id,
                title=item.exp.metadata.title,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                link=item.exp.metadata.link,
                summary=writer.gen_summary(desc, item.exp).summary
            ) for item in ranker.rank_exps(desc, mem.get_category("project")) if not __is_excluded(item.exp.id)
        ]

    match category:
        case "skills":
            return Section("Skills", truncate_list(_create_skills(**kwargs), max_items))
        case "education":
            return Section("Education", sort_by_date_desc(truncate_list(_create_education(**kwargs), max_items)))
        case "work":
            return Section("Experience", sort_by_date_desc(truncate_list(_create_work(**kwargs), max_items)))
        case "extracurricular":
            return Section("Extracurriculars", sort_by_date_desc(truncate_list(_create_work(**kwargs), max_items)))
        case "project":
            return Section("Project", sort_by_date_desc(truncate_list(_create_project(**kwargs), max_items)))

    return None