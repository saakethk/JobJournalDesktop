""" Take job description and parse relevant attributes from it """

from pydantic import BaseModel
from langchain_core.prompts import ChatPromptTemplate

from prompt_reader import Prompt

class JobDescState(BaseModel):
    """ Relevant extracted details from job description """
    job_title: str
    company: str
    requirements: list[str]

class JobDescParser:
    """ Parses relevant attributes from the job description """

    def __init__(self, llm):
        # construct the pipeline once

        prompt = ChatPromptTemplate.from_messages([
            ("system", Prompt.get("job_desc")),
            ("human", "{job_text}"),
        ])
        pipeline = prompt | llm.with_structured_output(JobDescState)
        self.parse = pipeline

    def parse(self, desc: str) -> JobDescState:

        return self.parse.invoke(desc)


if __name__ == "__main__":

    # running this with sample job description
    JOB_DESC_PATH = "data/example_job_desc.txt"
    with open(JOB_DESC_PATH, "r") as f:
        job_desc = f.read()

    print(job_desc)