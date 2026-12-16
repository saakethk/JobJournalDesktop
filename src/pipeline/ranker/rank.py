""" Rank candidate experiences by relevance to a parsed job description """

from typing import Optional
import torch

from ...memory import ExpDoc
from ...utils import Prompt, profile
from ..desc_parser import ParsedJobDesc
from ..bullets_gen import Bullet
from .models import RankedExp, RankedBullet, RankedSkill


class Ranker:
    """ Reranks candidate experiences against job requirements using a cross-encoder """

    def __init__(self, cross_encoder):
        self.model = cross_encoder

    @staticmethod
    def __format_query(desc: ParsedJobDesc) -> str:
        """ Transform parsed job description into query text for the reranker """
        return "Job Requirements:" + "\n".join(desc.requirements)

    @staticmethod
    def __format_exp(exp: ExpDoc) -> str:
        """ Transform experience document into text for the reranker """
        return exp.content

    @staticmethod
    def __format_bullet(bullet: Bullet) -> str:
        """ Transform experience document into text for the reranker """
        return bullet.bullet

    @profile
    def rank_exps(
        self,
        desc: ParsedJobDesc,
        experiences: list[ExpDoc],
        top_k: Optional[int] = None,
    ) -> list[RankedExp]:
        """ Rank experiences by descending relevance to the job description """

        if not experiences:
            return []

        query = self.__format_query(desc)
        documents = [self.__format_exp(exp) for exp in experiences]
        rankings = self.model.rank(
            query,
            documents,
            activation_fn=torch.nn.Sigmoid(),
            top_k=top_k,
            prompt=Prompt.get("exp_ranker")
        )

        return [
            RankedExp(
                exp=experiences[entry["corpus_id"]],
                score=float(entry["score"]),
            )
            for entry in rankings
        ]

    @profile
    def rank_bullets(
        self,
        desc: ParsedJobDesc,
        bullets: list[Bullet],
        top_k: Optional[int] = None,
    ) -> list[RankedBullet]:
        """ Rank bullets by descending relevance to the job description """

        if not bullets:
            return []

        query = self.__format_query(desc)
        documents = [self.__format_bullet(bullet) for bullet in bullets]
        rankings = self.model.rank(
            query,
            documents,
            activation_fn=torch.nn.Sigmoid(),
            top_k=top_k,
            prompt=Prompt.get("bullet_ranker")
        )

        return [
            RankedBullet(
                bullet=bullets[entry["corpus_id"]],
                score=float(entry["score"]),
            )
            for entry in rankings
        ]

    @profile
    def rank_skills(
        self,
        desc: ParsedJobDesc,
        skills: list[str],
        top_k: Optional[int] = None,
    ) -> list[RankedSkill]:
        """ Rank skills by descending relevance to the job description """

        if not skills:
            return []

        query = self.__format_query(desc)
        rankings = self.model.rank(
            query,
            skills,
            activation_fn=torch.nn.Sigmoid(),
            top_k=top_k,
            prompt=Prompt.get("skill_ranker")
        )

        return [
            RankedSkill(
                bullet=skills[entry["corpus_id"]],
                score=float(entry["score"]),
            )
            for entry in rankings
        ]
