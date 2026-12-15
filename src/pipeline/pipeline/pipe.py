""" Combines the full pipeline into easy-to-call function """

from ...memory import Memory
from ..bullets_gen import BulletsGenerator
from ..ranker import Ranker
from ..desc_parser import JobDescParser, ParsedJobDesc
from .models import Resume

class Pipeline:

    def __init__(self, llm, cross_encoder, mem_dir: str = "experiences"):
        self.desc = JobDescParser(llm)
        self.mem = Memory(mem_dir)
        self.bullets = BulletsGenerator(llm)
        self.ranker = Ranker(cross_encoder)

    def gen_resume(self, job_desc: str) -> Resume:
        # generates resume from raw job description

        parsed_job_desc: ParsedJobDesc = self.desc.parse(job_desc)
        print(parsed_job_desc)

