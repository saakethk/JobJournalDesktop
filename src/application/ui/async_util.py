"""Shared background-task helper running blocking work via asyncio.to_thread."""

from __future__ import annotations

import asyncio
import threading
from typing import Any, Callable, Optional, TypeVar

T = TypeVar("T")


def run_bg(
    page: Any,
    work: Callable[[], T],
    *,
    on_done: Optional[Callable[[T], None]] = None,
    on_error: Optional[Callable[[Exception], None]] = None,
) -> None:
    """Runs ``work`` off the event loop and invokes callbacks back on the Flet loop."""
    if hasattr(page, "run_task"):
        async def _runner() -> None:
            try:
                result = await asyncio.to_thread(work)
            except Exception as exc:
                if on_error is not None:
                    on_error(exc)
                return
            if on_done is not None:
                on_done(result)

        page.run_task(_runner)
        return

    def _fallback() -> None:
        try:
            result = work()
        except Exception as exc:
            if on_error is not None:
                on_error(exc)
            return
        if on_done is not None:
            on_done(result)

    threading.Thread(target=_fallback, daemon=True).start()
