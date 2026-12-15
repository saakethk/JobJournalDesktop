""" Combines the full pipeline into easy-to-call function """

from ...memory import Memory, ExpDoc
from ..bullets_gen import BulletsGenerator
from ..ranker import Ranker
from ..desc_parser import JobDescParser, ParsedJobDesc
from .models import Resume, Header, Section, EducationItem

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

    def __create_education(self, job_desc: ParsedJobDesc, max_n: int) -> Section:
        # creates education section for resume

        def create_education_item(item: ExpDoc) -> EducationItem:

            courses = self.mem.get_children(job_desc, item.id)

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

        if len(exps) > 1:
            # ranks education exps
            ranked_exps = self.ranker.rank_exps(job_desc, exps)
            exps = [item.exp for item in ranked_exps]

        return Section(title="Education", items=[create_education_item(exp) for exp in exps])

    def gen_resume(self, job_desc: str) -> Resume:
        # generates resume from raw job description

        parsed_job_desc: ParsedJobDesc = self.desc.parse(job_desc)
        print(parsed_job_desc)

        header = self.__create_header()
        print(header)

