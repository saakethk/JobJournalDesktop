""" Defines main class interface for reading and writing memory """

import re
from typing import Any, Optional
from pathlib import Path

from .models import ExpContainer, ExpDoc

class Memory:
    """ Main interface for all interactions involving memory """
    # TODO: add ability for evolving memory (appending or editing)

    def __init__(self, path: str):
        self.path = Path(path)
        self.exps = self.__load_experiences(self.path)

    def __load_experiences(self, root: Path, parent: Optional[ExpDoc | ExpContainer] = None) -> list[ExpDoc]:
        # loades experiences with hierarchy

        all_exps: list[ExpContainer | ExpDoc] = []

        for p in root.glob("*"):
            if p.is_dir():
                all_exps += self.__load_experiences(p, parent=ExpContainer(name=p.name, parent=parent))
            elif p.is_file() and p.suffix == ".md" and p.name != "links.md":
                all_exps.append(ExpDoc(p.read_text(encoding="utf-8"), parent=parent))

        return all_exps

    @staticmethod
    def _matches(exp: ExpDoc, filters: dict[str, Any]) -> bool:
        for key, expected in filters.items():
            actual = getattr(exp, key)
            if key == "metadata" and isinstance(expected, dict):
                if not all(getattr(actual, mk, None) == mv for mk, mv in expected.items()):
                    return False
            elif actual != expected:
                return False
        return True

    def read_all(self, **filters: Any) -> list[ExpDoc]:
        """ Return all loaded experiences, optionally filtered by ExpDoc fields """
        if not filters:
            return self.exps

        invalid = set(filters) - set(ExpDoc.model_fields)
        if invalid:
            raise ValueError(f"Invalid ExpDoc filter field(s): {sorted(invalid)}")

        return [exp for exp in self.exps if self._matches(exp, filters)]