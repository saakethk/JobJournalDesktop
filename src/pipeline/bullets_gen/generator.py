""" Generates bullet points based on experiences """

from langchain_core.prompts import ChatPromptTemplate

from ..desc_parser import ParsedJobDesc
from ...utils import Prompt, profile
from ...memory import ExpDoc
from .models import Bullets

class BulletsGenerator:
    """ Parses relevant attributes from the job description """

    def __init__(self, llm):
        self.pipe = self.__construct_pipeline(llm)

    def __construct_pipeline(self, llm):
        # construct pipeline with prompt and state

        prompt = ChatPromptTemplate.from_messages([
            ("system", Prompt.get("bullet_gen")),
            ("human", "Job Reqs: {job_reqs}\n\nExperience Context: {exp_text}"),
        ])
        return (prompt | llm.with_structured_output(Bullets))

    @profile
    def gen(self, job_desc: ParsedJobDesc, exp: ExpDoc) -> Bullets:

        job_reqs_str = "\n".join(job_desc.requirements)
        return self.pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exp.content})