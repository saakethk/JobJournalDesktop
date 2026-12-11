""" Take job description and parse relevant attributes from it """

from pydantic import BaseModel
from langchain_core.prompts import ChatPromptTemplate

from src.prompt_reader import Prompt
from src.profile import profile

class JobDescState(BaseModel):
    """ Relevant extracted details from job description """
    job_title: str
    company: str
    requirements: list[str]

class JobDescParser:
    """ Parses relevant attributes from the job description """

    def __init__(self, llm):
        self.llm = llm
        self.pipe = self.__construct_pipeline()

    def __construct_pipeline(self):
        # construct pipeline with prompt and state

        prompt = ChatPromptTemplate.from_messages([
            ("system", Prompt.get("job_desc")),
            ("human", "{job_text}"),
        ])
        return (prompt | self.llm.with_structured_output(JobDescState))

    @profile
    def parse(self, desc: str) -> JobDescState:

        return self.pipe.invoke(desc)