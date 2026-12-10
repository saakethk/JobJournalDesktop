""" Rank candidate experiences by relevance to a parsed job description """

from typing import Optional

import torch
from pydantic import BaseModel
from sentence_transformers import CrossEncoder

from src.job_desc import JobDescState
from src.memory import Exp
from src.profile import profile

DEFAULT_RANKER_PROMPT = (
    "Given a set of job requirements, retrieve relevant candidate experiences "
    "that correspond to the requirements."
)


class RankedExp(BaseModel):
    """ Experience paired with its cross-encoder relevance score """

    exp: Exp
    score: float


class ExpRanker:
    """ Reranks candidate experiences against job requirements using a cross-encoder """

    def __init__(
        self,
        model_name: str = "Qwen/Qwen3-Reranker-4B",
        prompt: str = DEFAULT_RANKER_PROMPT,
    ):
        self.model = CrossEncoder(
            model_name,
            prompts={"job_desc": prompt},
            default_prompt_name="job_desc",
        )

    @staticmethod
    def format_query(desc: JobDescState) -> str:
        """ Transform job description state into query text for the reranker """
        return "Job Requirements:" + "\n".join(desc.requirements)

    @staticmethod
    def format_exp(exp: Exp) -> str:
        """ Transform experience into document text for the reranker """
        return exp.content

    @profile
    def rank(
        self,
        desc: JobDescState,
        experiences: list[Exp],
        top_k: Optional[int] = None,
    ) -> list[RankedExp]:
        """ Rank experiences by descending relevance to the job description """
        if not experiences:
            return []

        query = self.format_query(desc)
        documents = [self.format_exp(exp) for exp in experiences]
        rankings = self.model.rank(
            query,
            documents,
            activation_fn=torch.nn.Sigmoid(),
            top_k=top_k,
        )

        return [
            RankedExp(
                exp=experiences[entry["corpus_id"]],
                score=float(entry["score"]),
            )
            for entry in rankings
        ]
