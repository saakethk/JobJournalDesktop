""" Defines main class interface for reading and writing memory """

import re
from typing import Optional
from pathlib import Path

from .models import ExpContainer, ExpDoc
# TODO: add ability for evolving memory

class Memory:

    def __init__(self, path: str):
        self.path = Path(path)

    def __load_experiences(self, parent: Optional[ExpDoc | ExpContainer] = None,) -> list[ExpContainer | ExpDoc]:
        # loades experiences with hierarchy

        all_exps: list[ExpContainer | ExpDoc] = []

        for p in self.path.glob("*"):
            if p.is_dir():
                all_exps += self.__load_experiences(p, parent=ExpContainer(name=p.name, parent=parent))
            elif p.is_file() and p.suffix == ".md" and p.name != "links.md":
                all_exps.append(ExpDoc(p.read_text(encoding="utf-8"), parent=parent))

        return all_exps