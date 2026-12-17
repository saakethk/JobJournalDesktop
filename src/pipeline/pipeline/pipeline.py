""" Combines the full pipeline into easy-to-call function """

from ...utils import profile
from ...memory import Memory, ExpDoc
from ..writer import Writer
from ..ranker import Ranker
from ..ingest import Ingest, ParsedJobDesc
from ..render import Renderer
from .models import Resume, CoverLetter, SkillItem
from .resume import create_header, create_section

# TODO: Work on cover letter

class Pipeline:
    """ Runs entire pipeline to generate various deliverables (resume, cover letter, ect.) """

    def __init__(self, llm, cross_encoder, mem_dir: str = "experiences"):
        self.ingest = Ingest(llm)
        self.mem = Memory(mem_dir)
        self.writer = Writer(llm)
        self.ranker = Ranker(cross_encoder)
        self.render = Renderer()

    def process_job_desc(self, desc: str) -> ParsedJobDesc:
        return self.ingest.parse(desc)

    @profile
    def gen_resume(self, desc: ParsedJobDesc) -> Resume:
        """ Generates resume from job description """

        header = create_header(self.mem)

        edu = create_section(
            name="Education", 
            category="education", 
            desc=desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_courses=5)

        skills = create_section(
            name="Skills", 
            category="skills",
            desc=desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_skills=5)

        work = create_section(
            name="Experience", 
            category="work",
            desc=desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_bullets=3)

        projs = create_section(
            name="Projects", 
            category="project",
            desc=desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            excluded_ids=[item.id for item in work.items])

        ecs = create_section(
            name="Extracurriculars", 
            category="extracurricular",
            desc=desc,
            mem=self.mem,
            ranker=self.ranker,
            writer=self.writer,
            max_bullets=3)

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

    def __retrieve_exps(self, exp_ids: list[str]) -> list[ExpDoc]:
        # retrieves all the expdoc objects associated with the list

        all_exps = set(exp_ids)
        for exp_id in exp_ids:
            for item in self.mem.get_children(exp_id):
                all_exps.add(item.id)

        return [self.mem.get_exp(id) for id in all_exps]

    @profile
    def gen_cover_letter(self, desc: ParsedJobDesc, exp_ids: list[str]) -> CoverLetter:
        """ Generates cover letter from job description """
        
        header = create_header(self.mem)

        return CoverLetter(
            header=header,
            paras=self.writer.gen_cover_letter(desc, self.__retrieve_exps(exp_ids))
        )

    @profile
    def gen_all(self, desc: str) -> tuple[Resume, CoverLetter]:
        """ Generates cover letter and resume from job description """

        parsed_desc: ParsedJobDesc = self.process_job_desc(desc)
        resume: Resume = self.gen_resume(parsed_desc)

        # gets relevant experiences from resume
        relevant_exp_ids: list[str] = []
        for sect in resume.sections:
            for sect_item in sect.items:
                if not isinstance(sect_item, SkillItem):
                    relevant_exp_ids.append(sect_item.id)

        cover_letter: CoverLetter = self.gen_cover_letter(parsed_desc, relevant_exp_ids)

        self.render.render(resume, "output/resume.docx")
        self.render.render(cover_letter, "output/cover_letter.docx")
        return resume, cover_letter

