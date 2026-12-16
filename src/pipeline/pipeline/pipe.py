""" Combines the full pipeline into easy-to-call function """

from ...memory import Memory, ExpDoc
from ..bullets_gen import BulletsGenerator, Bullet
from ..ranker import Ranker
from ..desc_parser import JobDescParser, ParsedJobDesc
from .models import Resume, Header, Section, EducationItem, WorkItem, ProjectItem, SkillItem

# TODO: Handle more than one level of experiences for creatign bulelt points for work items and others

class Pipeline:

    def __init__(self, llm, cross_encoder, mem_dir: str = "experiences"):
        self.desc = JobDescParser(llm)
        self.mem = Memory(mem_dir)
        self.bullets = BulletsGenerator(llm)
        self.ranker = Ranker(cross_encoder)

    def __create_header(self) -> Header:
        # creates header for resume

        profile = self.mem.get_reserved("profile")
        links = self.mem.get_reserved("links")
        del links["type"]

        return Header(
            name=f"{profile['first_name']} {profile['last_name']}",
            links=links
        )

    def __create_skills(self, job_desc: ParsedJobDesc, max_items: int) -> Section:
        # creates skills section for resume

        skills = self.mem.get_reserved("skills")
        del skills["type"]

        skill_lists: list[SkillItem] = []
        for list_name, list_items in skills.items():

            ranked_skills = self.ranker.rank_skills(job_desc, list_items)
            if len(ranked_skills) > max_items:
                ranked_skills = ranked_skills[:max_items]

            skill_lists.append(SkillItem(title=list_name, items=ranked_skills))

        return Section("Skills", skill_lists)

    def __create_education(self, job_desc: ParsedJobDesc, max_items: int) -> Section:
        # creates education section for resume

        def create_education_item(item: ExpDoc) -> EducationItem:

            courses = self.mem.get_children(item.id)

            if len(courses) > 1:
                # ranks course exps
                ranked_courses = self.ranker.rank_exps(job_desc, courses)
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
        # create work section for resume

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

