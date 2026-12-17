""" Combines the full pipeline into easy-to-call function """

from ...memory import Memory, ExpDoc
from ..writer import Writer, Bullet
from ..ranker import Ranker
from ..desc_parser import JobDescParser, ParsedJobDesc
from .models import Resume
from .resume import create_header, create_section

# TODO: Work on cover letter

class Pipeline:
    """ Runs entire pipeline to generate various deliverables (resume, cover letter, ect.) """

    def __init__(self, llm, cross_encoder, mem_dir: str = "experiences"):
        self.desc = JobDescParser(llm)
        self.mem = Memory(mem_dir)
        self.writer = Writer(llm)
        self.ranker = Ranker(cross_encoder)

    def gen_resume(self, desc: ParsedJobDesc) -> Resume:
        """ Generates resume from job description """

        parsed_desc: ParsedJobDesc = self.desc.parse(desc)

        header = create_header(self.mem)

        edu = create_section(
            name="Education", 
            category="education", 
            desc=parsed_desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_courses=5)
        print(edu)

        skills = create_section(
            name="Skills", 
            category="skills",
            desc=parsed_desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_skills=5)
        print(skills)

        work = create_section(
            name="Experience", 
            category="work",
            desc=parsed_desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_bullets=3)
        print(work)

        projs = create_section(
            name="Projects", 
            category="project",
            desc=parsed_desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            excluded_ids=[item.id for item in work.items])
        print(projs)

        ecs = create_section(
            name="Extracurriculars", 
            category="extracurricular",
            desc=parsed_desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_bullets=3)
        print(projs)

        return Resume(
            header=header,
            sections=[
                edu,
                skills,
                work,
                projs,
                ecs
            ]
        )


