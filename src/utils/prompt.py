"""Prompt template retrieval from the bundled prompts directory."""

from __future__ import annotations

from pathlib import Path
import sys


def _resolve_prompts_dir() -> Path:
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        return Path(meipass) / "prompts"
    return Path(__file__).resolve().parents[2] / "prompts"


class Prompt:
    _prompts_dir: Path = _resolve_prompts_dir()
    _mapping: dict[str, Path] | None = None

    @classmethod
    def __load_mapping(cls) -> None:
        prompts_dir = _resolve_prompts_dir()
        cls._prompts_dir = prompts_dir
        mapping: dict[str, Path] = {}
        if prompts_dir.exists():
            for path in prompts_dir.rglob("*.prompt"):
                mapping[path.name] = path
        cls._mapping = mapping

    @classmethod
    def get(cls, prompt_name: str) -> str:
        if cls._mapping is None:
            cls.__load_mapping()
        assert cls._mapping is not None
        filename = f"{prompt_name}.prompt"
        if filename in cls._mapping:
            return cls._mapping[filename].read_text(encoding="utf-8")
        raise FileNotFoundError(f"Prompt file for '{prompt_name}' not found in {cls._prompts_dir}")
