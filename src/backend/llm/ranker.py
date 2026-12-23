"""LLM-based relevance ranker driven by prompts in prompts/ranking/."""

from __future__ import annotations

import logging
import re
import threading
from typing import Any, Optional

from langchain_core.prompts import ChatPromptTemplate
from pydantic import BaseModel, Field

from ...memory.models import ExpDoc as MemExpDoc
from ...pipeline.ingest import ParsedJobDesc
from ...pipeline.writer import Bullet
from ...utils import Prompt
from .client import LLMClient

logger = logging.getLogger(__name__)


class _RankedEntry(BaseModel):
    index: int = Field(description="0-based index of the candidate item")
    score: float = Field(ge=0.0, le=1.0, description="Relevance score between 0.0 and 1.0")


class _RankingResult(BaseModel):
    rankings: list[_RankedEntry] = Field(description="Scores for every provided candidate index")


class _ScoredItem:
    def __init__(self, **kwargs: Any):
        for key, value in kwargs.items():
            setattr(self, key, value)


class LLMRanker:
    """Ranks experiences, bullets, and skills using the configured LLM and ranking prompts."""

    def __init__(self, llm: LLMClient):
        self._llm = llm
        self._chains: dict[str, Any] = {}
        self._lock = threading.Lock()

    def reset_clients(self) -> None:
        with self._lock:
            self._chains.clear()

    def _get_chain(self, prompt_name: str) -> Any:
        with self._lock:
            if prompt_name not in self._chains:
                prompt = ChatPromptTemplate.from_messages([
                    ("system", Prompt.get(prompt_name)),
                    (
                        "human",
                        "Target Role: {job_title}\n"
                        "Company: {company}\n"
                        "Job Requirements:\n{requirements}\n\n"
                        "Candidates:\n{candidates}",
                    ),
                ])
                self._chains[prompt_name] = prompt | self._llm.get_chat_model().with_structured_output(_RankingResult)
            return self._chains[prompt_name]

    def _score_items(
        self,
        prompt_name: str,
        desc: ParsedJobDesc,
        formatted_items: list[str],
        *,
        use_llm: bool = True,
    ) -> list[tuple[int, float]]:
        count = len(formatted_items)
        if count == 0:
            return []
        if count == 1:
            return [(0, 1.0)]
        if not use_llm or not self._llm.has_api_key():
            return [(i, 0.0) for i in range(count)]

        numbered = "\n".join(f"[{i}] {text}" for i, text in enumerate(formatted_items))
        reqs = "\n".join(f"- {r}" for r in desc.requirements) if desc.requirements else "(none listed)"
        try:
            result: _RankingResult = self._get_chain(prompt_name).invoke({
                "job_title": desc.job_title or "Not specified",
                "company": desc.company or "Not specified",
                "requirements": reqs,
                "candidates": numbered,
            })
        except Exception as exc:
            logger.warning("LLM ranking failed for %s, preserving order: %s", prompt_name, exc)
            return [(i, 0.0) for i in range(count)]

        scores: dict[int, float] = {}
        for entry in result.rankings:
            if 0 <= entry.index < count and entry.index not in scores:
                scores[entry.index] = float(entry.score)
        for i in range(count):
            scores.setdefault(i, 0.0)

        return sorted(scores.items(), key=lambda pair: pair[1], reverse=True)

    @staticmethod
    def _format_exp(exp: MemExpDoc) -> str:
        company = getattr(exp.metadata, "company", "") or ""
        head = f"{exp.metadata.title} ({company})" if company else exp.metadata.title
        body = re.sub(r"\s+", " ", exp.content).strip()[:600]
        return f"{head}: {body}" if body else head

    def rank_exps(
        self,
        desc: ParsedJobDesc,
        experiences: list[MemExpDoc],
        top_k: Optional[int] = None,
        *,
        use_llm: bool = True,
    ) -> list[_ScoredItem]:
        if not experiences:
            return []
        ordered = self._score_items("exp_ranker", desc, [self._format_exp(e) for e in experiences], use_llm=use_llm)
        ranked = [_ScoredItem(exp=experiences[idx], score=score) for idx, score in ordered]
        return ranked[:top_k] if top_k is not None else ranked

    def rank_bullets(
        self,
        desc: ParsedJobDesc,
        bullets: list[Bullet],
        top_k: Optional[int] = None,
        *,
        use_llm: bool = True,
    ) -> list[_ScoredItem]:
        if not bullets:
            return []
        ordered = self._score_items("bullet_ranker", desc, [b.bullet for b in bullets], use_llm=use_llm)
        ranked = [_ScoredItem(bullet=bullets[idx], score=score) for idx, score in ordered]
        return ranked[:top_k] if top_k is not None else ranked

    def rank_skills(
        self,
        desc: ParsedJobDesc,
        skills: list[str],
        top_k: Optional[int] = None,
        *,
        use_llm: bool = True,
    ) -> list[_ScoredItem]:
        if not skills:
            return []
        ordered = self._score_items("skill_ranker", desc, list(skills), use_llm=use_llm)
        ranked = [_ScoredItem(skill=skills[idx], score=score) for idx, score in ordered]
        return ranked[:top_k] if top_k is not None else ranked
