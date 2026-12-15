""" Rank candidate experiences by relevance to a parsed job description """

from typing import Optional

import torch
from sentence_transformers import CrossEncoder

from ...memory import ExpDoc
from ...utils import Prompt, profile
from ..desc_parser import ParsedJobDesc
from ..bullets_gen import Bullet
from .models import RankedExp, RankedBullet


class Ranker:
    """ Reranks candidate experiences against job requirements using a cross-encoder """

    def __init__(
        self,
        model_name: str = "Qwen/Qwen3-Reranker-0.6B",
    ):
        self.model = CrossEncoder(
            model_name,
            prompts={"exps": Prompt.get("exp_ranker"), "bullets": Prompt.get("bullet_ranker")}
        )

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
            prompt_name="exps"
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
    ) -> list[RankedExp]:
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
            prompt_name="bullets"
        )

        return [
            RankedBullet(
                exp=bullets[entry["corpus_id"]],
                score=float(entry["score"]),
            )
            for entry in rankings
        ]
