""" Take job description and parse relevant attributes from it """

from pydantic import BaseModel
from langchain_core.prompts import ChatPromptTemplate

from ...utils import Prompt, profile
from .models import ParsedJobDesc

class JobDescParser:
    """ Parses relevant attributes from the job description """

    def __init__(self, llm):
        self.pipe = self.__construct_pipeline(llm)

    def __construct_pipeline(self, llm):
        # construct pipeline with prompt and state

        prompt = ChatPromptTemplate.from_messages([
            ("system", Prompt.get("job_desc")),
            ("human", "{job_text}"),
        ])
        return (prompt | llm.with_structured_output(ParsedJobDesc))

    @profile
    def parse(self, desc: str) -> ParsedJobDesc:

        return self.pipe.invoke(desc)