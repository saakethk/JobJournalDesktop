"""Zero-dependency lexical overlap ranker for experiences, bullets, and skills."""

from __future__ import annotations

import re
from typing import Any, Optional

from ...memory.models import ExpDoc as MemExpDoc
from ...pipeline.ingest import ParsedJobDesc
from ...pipeline.writer import Bullet

STOPWORDS = frozenset({
    "the", "and", "for", "with", "from", "that", "this", "have", "will", "your",
    "you", "our", "are", "was", "were", "has", "had", "not", "but", "all", "any",
    "can", "into", "about", "over", "more", "than", "such", "also", "using", "use",
    "used", "work", "working", "experience", "strong", "ability", "skills", "skill",
    "required", "preferred", "plus", "including", "related", "knowledge", "team",
})


def tokenize(text: str) -> set[str]:
    return {
        tok
        for tok in re.findall(r"[a-z0-9+#.]{2,}", (text or "").lower())
        if tok not in STOPWORDS
    }


class _ScoredItem:
    def __init__(self, **kwargs: Any):
        for key, value in kwargs.items():
            setattr(self, key, value)


class KeywordRanker:
    """Scores experiences, bullets, and skills by lexical overlap with a job description."""

    @staticmethod
    def _query_terms(desc: ParsedJobDesc) -> tuple[set[str], str]:
        raw = " ".join([desc.job_title, desc.company, *desc.requirements])
        return tokenize(raw), raw.lower()

    @staticmethod
    def _score(query_tokens: set[str], query_raw: str, text: str) -> float:
        if not query_tokens:
            return 0.0
        doc_tokens = tokenize(text)
        overlap = len(query_tokens & doc_tokens)
        low = (text or "").strip().lower()
        bonus = 1.5 if (low and len(low) <= 24 and low in query_raw) else 0.0
        return float(overlap) + bonus

    def rank_exps(
        self,
        desc: ParsedJobDesc,
        experiences: list[MemExpDoc],
        top_k: Optional[int] = None,
    ) -> list[_ScoredItem]:
        if not experiences:
            return []
        q_tokens, q_raw = self._query_terms(desc)
        ranked = [
            _ScoredItem(
                exp=exp,
                score=self._score(
                    q_tokens,
                    q_raw,
                    f"{exp.metadata.title} {getattr(exp.metadata, 'company', '')} {exp.content}",
                ),
            )
            for exp in experiences
        ]
        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked[:top_k] if top_k is not None else ranked

    def rank_bullets(
        self,
        desc: ParsedJobDesc,
        bullets: list[Bullet],
        top_k: Optional[int] = None,
    ) -> list[_ScoredItem]:
        if not bullets:
            return []
        q_tokens, q_raw = self._query_terms(desc)
        ranked = [
            _ScoredItem(bullet=b, score=self._score(q_tokens, q_raw, b.bullet))
            for b in bullets
        ]
        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked[:top_k] if top_k is not None else ranked

    def rank_skills(
        self,
        desc: ParsedJobDesc,
        skills: list[str],
        top_k: Optional[int] = None,
    ) -> list[_ScoredItem]:
        if not skills:
            return []
        q_tokens, q_raw = self._query_terms(desc)
        ranked = [
            _ScoredItem(skill=s, score=self._score(q_tokens, q_raw, s))
            for s in skills
        ]
        ranked.sort(key=lambda r: r.score, reverse=True)
        return ranked[:top_k] if top_k is not None else ranked
