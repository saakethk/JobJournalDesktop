""" Defines functions for generating a resume """

from typing import Any, Optional

from ...memory import Memory, ExpDoc
from ..ranker import Ranker
from ..desc_parser import ParsedJobDesc
from .models import (
    Header, Section,
    SkillItem, EducationItem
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

def create_section(name: str, category: str, desc: ParsedJobDesc, mem: Memory, ranker: Ranker, **kwargs) -> Optional[Section]:
    # creates general section for resume

    def _create_skills(max_skills: int) -> list[SkillItem]:
        return [
            SkillItem(
                title=skill_list_name, 
                items=process_list(ranker.rank_skills(desc, skill_list_items), max_skills)
            ) for skill_list_name, skill_list_items in mem.get_reserved("skills") if skill_list_name != "type"
        ]

    def _create_education(max_courses: int) -> list[EducationItem]:
        return [
            EducationItem(
                title=item.metadata.title,
                degree_type=item.metadata.degree,
                start_date=item.metadata.start_date,
                end_date=item.metadata.end_date,
                relevant_courses=[course.metadata.title for course in courses]
            ) for item in ranker.rank_exps(desc, mem.get_category("education"))
        ]

    match category:
        case "skills":
            return _create_skills(**kwargs)
        case "education":



    return Section(title=name, items=[])


def __create_education(self, mem: Memory, ranker: Ranker, job_desc: ParsedJobDesc, max_items: int) -> Section:
    # creates education section for resume

    def create_education_item(item: ExpDoc) -> EducationItem:

        courses = mem.get_children(item.id)

        if len(courses) > 1:
            ranked_courses = ranker.rank_exps(job_desc, courses)
            courses = [item.exp for item in ranked_courses]

        return EducationItem(
            title=item.metadata.title,
            degree_type=item.metadata.degree,
            start_date=item.metadata.start_date,
            end_date=item.metadata.end_date,
            relevant_courses=[course.metadata.title for course in courses]
        )

    exps = self.mem.get_category("education")

    if len(exps) > max_items:
        # ranks education exps
        ranked_exps = self.ranker.rank_exps(job_desc, exps)
        exps = [item.exp for item in ranked_exps]

    return Section(title="Education", items=[create_education_item(exp) for exp in exps])

def __create_work(self, job_desc: ParsedJobDesc, max_bullets: int, max_items: int) -> Section:
    # create work section for resume

    def create_work_item(item: ExpDoc) -> EducationItem:

        child_exps = self.mem.get_children(item.id)

        bullets: list[Bullet] = []
        for child_exp in child_exps:
            bullets.extend(self.bullets.gen_bullets(job_desc, child_exp).bullets)

        if len(bullets) > 1:
            # ranks bullets associated with experience
            ranked_bullets = self.ranker.rank_bullets(job_desc, bullets)
            bullets = [item.bullet for item in ranked_bullets]

        if len(bullets) > max_bullets:
            # limit bullet points
            bullets = bullets[:max_bullets]

        return WorkItem(
            title=item.metadata.title,
            company=item.metadata.company,
            location=item.metadata.location,
            start_date=item.metadata.start_date,
            end_date=item.metadata.end_date,
            bullets=bullets
        )

    exps = self.mem.get_category("work")

    if len(exps) > max_items:
        # ranks work exps
        ranked_exps = self.ranker.rank_exps(job_desc, exps)
        exps = [item.exp for item in ranked_exps[:max_items]]

    return Section(title="Experience", items=[create_work_item(exp) for exp in exps])

def __create_projects(self, job_desc: ParsedJobDesc, max_items: int) -> Section:
    # create projects section for resume

    def create_project_item(item: ExpDoc) -> ProjectItem:
        return ProjectItem(
            title=item.metadata.title,
            start_date=item.metadata.start_date,
            end_date=item.metadata.end_date,
            link=item.metadata.link,
            summary=self.bullets.gen_summary(job_desc, item).summary
        )

    projs = self.mem.get_category("project")
    projs = [proj for proj in projs if self.mem.get_parent(proj.id) is None] # removes projects part of other experiences

    if len(projs) > max_items:
        # ranks proj exps
        ranked_projs = self.ranker.rank_exps(job_desc, projs)
        projs = [item.exp for item in ranked_projs[:max_items]]

    return Section(title="Projects", items=[create_project_item(exp) for exp in projs])

def __create_extracurricular(self, job_desc: ParsedJobDesc, max_items: int) -> Section:
    # create projects section for resume

    def create_extracurricular_item(item: ExpDoc) -> ExtracurricularItem:
        return ExtracurricularItem(
            title=item.metadata.title,
            role=item.metadata.role,
            location=item.metadata.location,
            start_date=item.metadata.start_date,
            end_date=item.metadata.end_date,
            bullets=self.bullets.gen_bullets(job_desc, item)
        )

    ecs = self.mem.get_category("extracurriculars")
    projs = [proj for proj in ecs if self.mem.get_parent(proj.id) is None] # removes projects part of other experiences

    if len(projs) > max_items:
        # ranks proj exps
        ranked_projs = self.ranker.rank_exps(job_desc, projs)
        projs = [item.exp for item in ranked_projs[:max_items]]

    return Section(title="Extracurriculars", items=[create_extracurricular_item(exp) for exp in ecs])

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