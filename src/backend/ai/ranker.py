"""LLM-based relevance ranker using LLMClient.structured()."""

from __future__ import annotations

from dataclasses import dataclass
import logging
import re
from typing import Any, Optional

from langchain_core.messages import HumanMessage, SystemMessage

from ..errors import AIAuthError, AIConfigError, AIError
from .client import LLMClient, load_prompt
from .schemas import Bullet, ParsedJobDesc, RankingOutput

logger = logging.getLogger(__name__)


@dataclass
class RankedResult:
    """Wrapper returned by rank_* methods with degraded flag."""

    items: list[Any]
    degraded: bool = False


class _ScoredItem:
    def __init__(self, **kwargs: Any) -> None:
        for key, value in kwargs.items():
            setattr(self, key, value)


class LLMRanker:
    """Ranks experiences, bullets, and skills using the configured LLM."""

    def __init__(self, llm: LLMClient) -> None:
        self._llm = llm

    def reset_clients(self) -> None:
        return None

    def _score_items(
        self,
        prompt_name: str,
        desc: ParsedJobDesc,
        formatted_items: list[str],
        *,
        use_llm: bool = True,
    ) -> tuple[list[tuple[int, float]], bool]:
        count = len(formatted_items)
        if count == 0:
            return [], False
        if count == 1:
            return [(0, 1.0)], False
        if not use_llm:
            return [(i, 0.0) for i in range(count)], False

        numbered = "\n".join(f"[{i}] {text}" for i, text in enumerate(formatted_items))
        reqs = "\n".join(f"- {r}" for r in desc.requirements) if desc.requirements else "(none listed)"
        messages = [
            SystemMessage(content=load_prompt(prompt_name)),
            HumanMessage(
                content=(
                    f"Target Role: {desc.job_title or 'Not specified'}\n"
                    f"Company: {desc.company or 'Not specified'}\n"
                    f"Job Requirements:\n{reqs}\n\n"
                    f"Candidates:\n{numbered}"
                )
            ),
        ]
        try:
            result = self._llm.structured(RankingOutput, messages, step=prompt_name)
        except (AIConfigError, AIAuthError):
            raise
        except AIError as exc:
            if exc.code in ("rate_limit", "timeout", "invalid_output"):
                logger.warning("Ranking degraded for %s (%s), preserving order: %s", prompt_name, exc.code, exc)
                return [(i, 0.0) for i in range(count)], True
            raise

        scores: dict[int, float] = {}
        for entry in result.rankings:
            if 0 <= entry.index < count and entry.index not in scores:
                scores[entry.index] = float(entry.score)
        for i in range(count):
            scores.setdefault(i, 0.0)

        return sorted(scores.items(), key=lambda pair: pair[1], reverse=True), False

    @staticmethod
    def _format_exp(exp: Any) -> str:
        company = getattr(exp.metadata, "company", "") or ""
        head = f"{exp.metadata.title} ({company})" if company else exp.metadata.title
        body = re.sub(r"\s+", " ", exp.content).strip()[:600]
        return f"{head}: {body}" if body else head

    def rank_exps(
        self,
        desc: ParsedJobDesc,
        experiences: list[Any],
        top_k: Optional[int] = None,
        *,
        use_llm: bool = True,
    ) -> list[_ScoredItem]:
        if not experiences:
            return []
        ordered, _ = self._score_items(
            "exp_ranker", desc, [self._format_exp(e) for e in experiences], use_llm=use_llm
        )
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
        ordered, _ = self._score_items("bullet_ranker", desc, [b.bullet for b in bullets], use_llm=use_llm)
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
        ordered, _ = self._score_items("skill_ranker", desc, list(skills), use_llm=use_llm)
        ranked = [_ScoredItem(skill=skills[idx], score=score) for idx, score in ordered]
        return ranked[:top_k] if top_k is not None else ranked
