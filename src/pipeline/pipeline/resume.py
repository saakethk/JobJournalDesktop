""" Defines functions for generating a resume """

from typing import Any, Optional

from ...memory import Memory, ExpDoc
from ..writer import Writer
from ..ranker import Ranker
from ..desc_parser import ParsedJobDesc
from .models import (
    Header, Section,
    SkillItem, EducationItem,
    ExpItem, Bullet, ProjectItem
)

def process_list(given: list[Any], key: str, max_size: int) -> list[str]:
    # truncate list and unpack item to return just str
    return [getattr(item, key, None) for item in (given[:max_size] if len(given) > max_size else given)]

def create_header(mem: Memory) -> Header:
    # creates header for resume

    profile = mem.get_reserved("profile")
    links = mem.get_reserved("links")
    del links["type"]

    return Header(name=f"{profile['first_name']} {profile['last_name']}",
                  links=links)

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
            ) for skill_list_name, skill_list_items in mem.get_reserved("skills") if skill_list_name != "type"
        ]

    def _create_education(max_courses: int) -> list[EducationItem]:
        return [
            EducationItem(
                title=item.exp.metadata.title,
                degree_type=item.exp.metadata.degree,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                relevant_courses=[
                    # ranks the courses by relevance to job description
                    course.exp.metadata.title for course in ranker.rank_exps(desc, mem.get_children(item.id))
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
                title=item.exp.metadata.title,
                company=item.exp.metadata.company,
                location=item.exp.metadata.location,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                bullets=process_list(
                    given=[bullet_item.bullet for bullet_item in ranker.rank_bullets(desc, __get_bullets(item))],
                    key="bullet",
                    max_size=max_bullets)
            ) for item in ranker.rank_exps(desc, mem.get_category(category))
        ]

    def _create_project(excluded_ids: set) -> list[ProjectItem]:
        return [
            ProjectItem(
                title=item.exp.metadata.title,
                start_date=item.exp.metadata.start_date,
                end_date=item.exp.metadata.end_date,
                link=item.exp.metadata.link,
                summary=writer.gen_summary(desc, item).summary
            ) for item in ranker.rank_exps(desc, mem.get_category("project")) if item.exp.id not in excluded_ids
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


def gen_resume(self, job_desc: str) -> Resume:
    # generates resume from raw job description

    parsed_job_desc: ParsedJobDesc = self.desc.parse(job_desc)
    print(parsed_job_desc)

    header = self.__create_header()
    print(header)

    edu = self.__create_education(parsed_job_desc, 2)
    print(edu)

    skills = self.__create_skills(parsed_job_desc, 7)
    print(skills)

    work = self.__create_work(parsed_job_desc, 3, 3)
    print(work)

    projs = self.__create_projects(parsed_job_desc, 3)
    print(projs)