""" Schemas for description parsers """

from pydantic import BaseModel

class ParsedJobDesc(BaseModel):
    """ Relevant extracted details from job description """
    
    job_title: str
    company: str
    requirements: list[str]