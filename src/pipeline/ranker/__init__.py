"""Submodule to rank experiences in memory in relation to parsed description."""

from __future__ import annotations

from .models import RankedBullet, RankedExp

__all__ = [
    "RankedExp",
    "RankedBullet",
    "Ranker",
]


def __getattr__(name: str):
    if name == "Ranker":
        from .ranker import Ranker
        return Ranker
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
