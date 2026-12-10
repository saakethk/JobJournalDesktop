""" Interface to expose experiences dataset """

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field





def parse_metadata(text: str) -> Meta:
    """ Parse frontmatter metadata for an experience from markdown text """
    extracted = re.search(r"---(.+?)---", text.strip(), re.DOTALL)
    if not extracted:
        raise ValueError("Missing frontmatter metadata block delimited by '---'")

    parsed = {
        key.strip(): value.strip()
        for line in extracted.group(1).splitlines()
        if line.strip()
        for key, value in [line.split(":", 1)]
    }

    if parsed.get("type") == "work":
        return CompanyMeta(**parsed)
    return Meta(**parsed)


def parse_exp(text: str, parent: Optional[Exp | ExpContainer] = None) -> Exp:
    """ Parse metadata and markdown body for a single experience """
    body_start = text.find("---", 3)
    content = text[body_start + 3:].strip() if body_start != -1 else text.strip()
    return Exp(
        parent=parent,
        metadata=parse_metadata(text),
        content=content,
        associated=[],
    )


def load_experiences(
    path: Path | str = Path("experiences"),
    parent: Optional[Exp | ExpContainer] = None,
) -> list[ExpContainer | Exp]:
    """ Create a hierarchy of experiences to traverse """
    root = Path(path)
    all_exps: list[ExpContainer | Exp] = []

    for p in root.glob("*"):
        if p.is_dir():
            all_exps += load_experiences(p, parent=ExpContainer(name=p.name, parent=parent))
        elif p.is_file() and p.suffix == ".md" and p.name != "links.md":
            all_exps.append(parse_exp(p.read_text(encoding="utf-8"), parent))

    return all_exps


class Memory:
    """ Interface to load and access the experiences dataset """

    def __init__(self, path: Path | str = Path("experiences")):
        self.path = Path(path)
        self.experiences = self.load(self.path)

    @staticmethod
    def load(path: Path | str = Path("experiences")) -> list[ExpContainer | Exp]:
        """ Load all experiences from the given directory """
        return load_experiences(Path(path))
