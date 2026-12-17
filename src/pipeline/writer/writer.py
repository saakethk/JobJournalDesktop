
from langchain_core.prompts import ChatPromptTemplate

from ...utils import Prompt, profile
from ...memory import ExpDoc
from ..ingest import ParsedJobDesc
from .models import Bullets, Summary, CoverLetter

class Writer:
    """ Helps to write bullet points, summaries, and cover letter """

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
        """ Generates bullet points for a specific experience """

        job_reqs_str = "\n".join(job_desc.requirements)
        return self.bullets_pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exp.content})

    @profile
    def gen_summary(self, job_desc: ParsedJobDesc, exp: ExpDoc) -> Summary:
        """ Generates summary for a specific experience """

        job_reqs_str = "\n".join(job_desc.requirements)
        return self.summary_pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exp.content})

    @profile
    def gen_cover_letter(self, job_desc: ParsedJobDesc, exps: list[ExpDoc]) -> CoverLetter:
        """ Generates cover letter for a specific experience """

        job_reqs_str = "\n".join(job_desc.requirements)
        exps_str = "\n".join([f"{exp.metadata.model_dump()}: {exp.content}" for exp in exps])
        return self.cover_letter_pipe.invoke({"job_reqs": job_reqs_str, "exp_text": exps_str})