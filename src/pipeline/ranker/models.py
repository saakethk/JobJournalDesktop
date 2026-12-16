""" Models for experience ranking """

from pydantic import BaseModel

from ...memory.models import ExpDoc
from ..bullets_gen import Bullet


class RankedExp(BaseModel):
    """ Experience document paired with its cross-encoder relevance score """

    exp: ExpDoc
    score: float

class RankedBullet(BaseModel):
    """ Bullet paired with its cross-encoder relevance score """

    bullet: Bullet
    score: float
