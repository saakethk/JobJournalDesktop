""" Combines the full pipeline into easy-to-call function """

from ...memory import Memory, ExpDoc
from ..bullets_gen import BulletsGenerator, Bullet
from ..ranker import Ranker
from ..desc_parser import JobDescParser, ParsedJobDesc
from .models import Resume, Header, Section, EducationItem, WorkItem, ProjectItem, SkillItem, ExtracurricularItem

# TODO: Handle more than one level of experiences for creatign bulelt points for work items and others

class Pipeline:

    def __init__(self, llm, cross_encoder, mem_dir: str = "experiences"):
        self.desc = JobDescParser(llm)
        self.mem = Memory(mem_dir)
        self.bullets = BulletsGenerator(llm)
        self.ranker = Ranker(cross_encoder)


