"""Pipeline package with lazy export for Pipeline."""

from __future__ import annotations

__all__ = ["Pipeline"]


def __getattr__(name: str):
    if name == "Pipeline":
        from .pipeline import Pipeline
        return Pipeline
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
