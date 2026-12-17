""" Defines functions for generating a resume """

from typing import Any, Optional

from ...memory import Memory, ExpDoc
from ..writer import Writer, Bullet
from ..ranker import Ranker
from ..ingest import ParsedJobDesc
from .models import (
    Header, Section,
    SkillItem, EducationItem,
    ExpItem, ProjectItem
)

def process_list(given: list[Any], key: str, max_size: int) -> list[str]:
    # truncate list and unpack item to return just str
    return [getattr(item, key, None) for item in (given[:max_size] if len(given) > max_size else given)]

def create_header(mem: Memory) -> Header:
    # creates header for resume

    profile = mem.get_reserved("profile")
    return Header(name=f"{profile['first_name']} {profile['last_name']}",
                  links={key: val for key, val in mem.get_reserved("links").items() if key != "type"})

def create_section(name: str, category: str, desc: ParsedJobDesc, mem: Memory, ranker: Ranker, writer: Writer, **kwargs) -> Optional[Section]:
    # creates general section for resume

    def _create_skills(max_skills: int) -> list[SkillItem]:
        return [
            SkillItem(
                title=skill_list_name, 
                items=process_list(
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
                relevant_courses=[
                    # ranks the courses by relevance to job description
                    course.exp.metadata.title for course in ranker.rank_exps(desc, mem.get_children(item.exp.id))
                ]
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
        return [
            ProjectItem(
                id=item.exp.id,
                title=item.exp.metadata.title,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                link=item.exp.metadata.link,
                summary=writer.gen_summary(desc, item.exp).summary
            ) for item in ranker.rank_exps(desc, mem.get_category("project")) if (item.exp.id not in excluded_ids) and (mem.get_parent(item.exp.id) not in excluded_ids)
        ]

    match category:
        case "skills":
            return Section("Skills", _create_skills(**kwargs))
        case "education":
            return Section("Education", _create_education(**kwargs))
        case "work":
            return Section("Experience", _create_work(**kwargs))
        case "extracurricular":
            return Section("Extracurriculars", _create_work(**kwargs))
        case "project":
            return Section("Project", _create_project(**kwargs))

    return None