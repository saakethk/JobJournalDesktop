""" Models for experience ranking """

from pydantic import BaseModel

from ...memory.models import ExpDoc


class RankedExp(BaseModel):
    """ Experience document paired with its cross-encoder relevance score """

    exp: ExpDoc
    score: float
