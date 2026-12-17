""" Generates bullet points based on experiences """

from langchain_core.prompts import ChatPromptTemplate

from ...utils import Prompt, profile
from ...memory import ExpDoc
from ..desc_parser import ParsedJobDesc
from .models import Bullets, Summary, CoverLetter

# TODO: combine desc parser into this as well

class Writer:
    """ Parses relevant attributes from the job description """

    def __init__(self, llm):
        self.bullets_pipe = self.__construct_bullets_pipeline(llm)
        self.summary_pipe = self.__construct_summary_pipeline(llm)
        self.cover_letter_pipe = self.__construct_cover_letter_pipeline(llm)

    def __construct_bullets_pipeline(self, llm):
        # construct pipeline with prompt and state

        prompt = ChatPromptTemplate.from_messages([
            ("system", Prompt.get("bullet_gen")),
            ("human", "Job Reqs:\n{job_reqs}\n\nExperience Context:\n{exp_text}"),
        ])
        return (prompt | llm.with_structured_output(Bullets))

    def __construct_summary_pipeline(self, llm):
        # construct pipeline with prompt and state

        prompt = ChatPromptTemplate.from_messages([
            ("system", Prompt.get("summary_gen")),
            ("human", "Job Reqs:\n{job_reqs}\n\nExperience Context:\n{exp_text}"),
        ])
        return (prompt | llm.with_structured_output(Summary))

    def __construct_cover_letter_pipeline(self, llm):
            # construct pipeline with prompt and state
    
            prompt = ChatPromptTemplate.from_messages([
                ("system", Prompt.get("cover_letter_gen")),
                ("human", "Job Reqs:\n{job_reqs}\n\nExperience Context:\n{exp_text}"),
            ])
            return (prompt | llm.with_structured_output(CoverLetter))

    @profile
    def gen_bullets(self, job_desc: ParsedJobDesc, exp: ExpDoc) -> Bullets:

        job_reqs_str = "\n".join(job_desc.requirements)
        return self.bullets_pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exp.content})

    @profile
    def gen_summary(self, job_desc: ParsedJobDesc, exp: ExpDoc) -> Summary:

        job_reqs_str = "\n".join(job_desc.requirements)
        return self.summary_pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exp.content})

    @profile
    def gen_cover_letter(self, job_desc: ParsedJobDesc, exps: list[ExpDoc]) -> CoverLetter:

        job_reqs_str = "\n".join(job_desc.requirements)
        exps_str = "\n".join([f"{exp.metadata.model_dump()}: {exp.content}" for exp in exps])
        return self.cover_letter_pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exps_str})