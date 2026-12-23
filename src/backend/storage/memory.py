"""Adapter wrapping src.memory.Memory with hierarchy helpers and GitHub sync."""

from __future__ import annotations

import json
import shutil
from collections.abc import Generator
from pathlib import Path
from typing import Any, Optional

from ..codecs import slugify
from ..github import Github
from ..github.models import DeviceCodeRes as GhDeviceCodeRes
from ..models import CATEGORY_FOLDER_MAP, DeviceCodeRes, ExpDoc, ExpMeta, UpdateRepoResult
from .experiences import Memory
from .experiences.models import (
    CompanyMeta,
    EducationMeta,
    ExtracurricularMeta,
    ProjectMeta,
)
from .experiences.models import ExpDoc as MemExpDoc
from .experiences.models import Meta as MemMeta
from .settings import DEFAULT_AUTH_PATH, DEFAULT_EXPERIENCES_DIR


def _convert_exp_doc(doc: MemExpDoc) -> ExpDoc:
    return ExpDoc(
        id=doc.id,
        metadata=ExpMeta.model_validate(doc.metadata.model_dump()),
        content=doc.content,
    )


def _build_mem_meta(metadata: dict[str, Any]) -> MemMeta:
    """Builds a valid src.memory.models.Meta subclass without failing on empty optional fields."""
    exp_type = str(metadata.get("type", "project")).strip().lower()
    base: dict[str, Any] = {
        "type": exp_type,
        "title": str(metadata.get("title", "")),
        "start_date": str(metadata.get("start_date", "")),
        "end_date": str(metadata.get("end_date")) if metadata.get("end_date") is not None else "Present",
    }
    if exp_type == "work":
        return CompanyMeta(
            **base,
            company=str(metadata.get("company") or ""),
            location=str(metadata.get("location") or ""),
        )
    if exp_type == "extracurricular":
        return ExtracurricularMeta(
            **base,
            company=str(metadata.get("company") or ""),
            location=str(metadata.get("location") or ""),
        )
    if exp_type == "education":
        return EducationMeta(**base, degree=str(metadata.get("degree") or ""))
    if exp_type == "project":
        link = metadata.get("link")
        return ProjectMeta(**base, link=str(link) if link else None)
    return MemMeta(**base)


def validate_experiences_dir(path: Path) -> bool:
    """Validates that `path` is either empty or a valid Job Journal experiences folder.

    Returns True if the folder is empty (needs initialization), or False if it is
    already a valid experiences folder. Raises ValueError with a readable reason otherwise.
    """
    entries = [p for p in path.iterdir() if p.name != ".DS_Store"]
    if not entries:
        return True

    required = sorted(Memory.RESERVED_FILES)
    missing = [name for name in required if not (path / name).is_file()]
    if missing:
        raise ValueError(
            "Folder must be empty or a valid Job Journal experiences folder "
            f"(missing: {', '.join(missing)})."
        )

    for filename in required:
        expected_type = filename[:-5]
        file_path = path / filename
        try:
            payload = json.loads(file_path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise ValueError(f"Invalid JSON in '{filename}': {exc}") from exc
        if not isinstance(payload, dict) or payload.get("type") != expected_type:
            raise ValueError(
                f"Invalid '{filename}': expected a JSON object with \"type\": \"{expected_type}\"."
            )

    try:
        Memory(root_dir=str(path))
    except Exception as exc:
        raise ValueError(f"Invalid experience file format: {exc}") from exc

    return False


class MemoryStore:
    """Manages local experience documents, reserved JSON files, hierarchy, and GitHub sync."""

    RESERVED_FILES = Memory.RESERVED_FILES

    def __init__(
        self,
        root_dir: str | Path = DEFAULT_EXPERIENCES_DIR,
        auth_checkpoint_path: str | Path = DEFAULT_AUTH_PATH,
    ):
        self._mem = Memory(root_dir=str(root_dir), auth_checkpoint_path=str(auth_checkpoint_path))
        self.docs: dict[str, ExpDoc] = {}
        self._sync_cache()

    def _sync_cache(self) -> None:
        self.docs = {doc_id: _convert_exp_doc(doc) for doc_id, doc in self._mem.docs.items()}

    @property
    def raw(self) -> Memory:
        return self._mem

    @property
    def root_dir(self) -> Path:
        return self._mem.root_dir

    @property
    def doc_paths(self) -> dict[str, Path]:
        return self._mem.doc_paths

    @property
    def reserved_file_info(self) -> dict[str, dict[str, Any]]:
        return self._mem.reserved_file_info

    def reload(self) -> None:
        self._mem.reload()
        self._sync_cache()

    def init_experiences(self) -> Path:
        path = self._mem.init_experiences()
        self._sync_cache()
        return path

    def get_parent(self, child_id: str) -> Optional[ExpDoc]:
        parent = self._mem.get_parent(child_id)
        return self.docs.get(parent.id) if parent is not None else None

    def get_children(self, parent_id: str) -> list[ExpDoc]:
        return [
            self.docs[ch.id]
            for ch in self._mem.get_children(parent_id)
            if ch.id in self.docs
        ]

    def get_category(self, category: str) -> list[ExpDoc]:
        return [
            self.docs[d.id]
            for d in self._mem.get_category(category)  # type: ignore[arg-type]
            if d.id in self.docs
        ]

    def top_level_docs(self) -> list[ExpDoc]:
        return [d for d in self.docs.values() if self.get_parent(d.id) is None]

    def unique_exp_id(self, title: str) -> str:
        base = slugify(title, fallback="experience")
        if base not in self.docs:
            return base
        idx = 2
        while f"{base}_{idx}" in self.docs:
            idx += 1
        return f"{base}_{idx}"

    def update_reserved(self, alias: str, data: dict[str, Any], merge: bool = True) -> dict[str, Any]:
        return self._mem.update_reserved(alias, data, merge=merge)

    def upsert_exp(
        self,
        exp_id: str,
        metadata: dict[str, Any],
        content: str,
        category_path: Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> Path:
        meta_obj = _build_mem_meta(metadata)
        folder = category_path or CATEGORY_FOLDER_MAP.get(meta_obj.type, "personal")
        path = self._mem.upsert_exp(
            exp_id=exp_id,
            metadata=meta_obj,
            content=content,
            category_path=folder,
            parent_id=parent_id,
        )
        updated = self._mem.docs.get(exp_id)
        if updated is not None:
            self.docs[exp_id] = _convert_exp_doc(updated)
        return path

    def delete_exp(self, exp_id: str) -> bool:
        deleted = self._mem.delete_exp(exp_id)
        if deleted:
            self._sync_cache()
        return deleted

    def move_exp_parent(self, exp_id: str, new_parent_id: Optional[str]) -> bool:
        if exp_id not in self.doc_paths:
            return False
        src_dir = self.doc_paths[exp_id].parent.resolve()

        if new_parent_id is None:
            doc = self.docs[exp_id]
            folder = CATEGORY_FOLDER_MAP.get(doc.metadata.type, "personal")
            dest_dir = (self.root_dir / folder / exp_id).resolve()
        else:
            if new_parent_id not in self.doc_paths:
                return False
            check_id: Optional[str] = new_parent_id
            while check_id is not None:
                if check_id == exp_id:
                    raise ValueError("Cannot move an experience inside itself or one of its children.")
                parent = self.get_parent(check_id)
                check_id = parent.id if parent else None
            dest_dir = (self.doc_paths[new_parent_id].parent / exp_id).resolve()

        if src_dir == dest_dir:
            return True
        if dest_dir.exists():
            raise ValueError(f"Destination already exists: {dest_dir.name}")
        dest_dir.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_dir), str(dest_dir))
        self._mem._touch_meta_updated()
        self.reload()
        return True

    def has_github_client_id(self) -> bool:
        return bool(Github.CLIENT_ID)

    def needs_github_auth(self) -> bool:
        return self._mem.needs_github_auth()

    def github_auth_state(self) -> tuple[bool, str]:
        try:
            return (False, "Sign in required") if self.needs_github_auth() else (True, "Connected")
        except Exception as exc:
            return False, f"Auth check failed: {exc}"

    def authenticate_github(self) -> Generator[Any, None, None]:
        for event in self._mem.authenticate_github():
            if isinstance(event, GhDeviceCodeRes):
                yield DeviceCodeRes(
                    user_code=str(event.user_code),
                    verification_uri=str(event.verification_uri),
                )
            else:
                yield event

    def sync_to_github(self, repo: str, owner: Optional[str] = None) -> UpdateRepoResult:
        res = self._mem.sync_to_github(repo=repo, owner=owner)
        return UpdateRepoResult(
            up_to_date=bool(getattr(res, "up_to_date", False)),
            owner=str(getattr(res, "owner", owner or "")),
            repo=str(getattr(res, "repo", repo)),
            branch=str(getattr(res, "branch", "main")),
            updated_files=list(getattr(res, "updated_files", [])),
            deleted_files=list(getattr(res, "deleted_files", [])),
        )

    def pull_from_github(self, repo: str, owner: Optional[str] = None) -> Path:
        path = self._mem.pull_from_github(repo=repo, owner=owner)
        self._sync_cache()
        return path
