""" Defines main class interface for reading and writing memory """

import json
import os
import shutil
import tempfile
from collections.abc import Generator
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from ...github import Github
from ...github.models import DeviceCodeRes, SuccessAuthStatus, UpdateRepoResult
from .models import ExpDoc, ExpTypes, Meta


class Memory:
    """ Provides interface for referencing and managing experience memory """

    PARSER_VERSION = "0.0.1"
    RESERVED_DIRS = {"assets"}
    RESERVED_FILES = {"links.json", "meta.json", "profile.json", "skills.json"}

    def __init__(self, root_dir: str = "experiences", auth_checkpoint_path: str = "auth.json"):
        self.root_dir = Path(root_dir)
        self.auth_checkpoint_path = auth_checkpoint_path

        # helper functions
        self.get_file_graph_key = lambda x: os.path.basename(os.path.dirname(x))
        self.get_dir_graph_key = lambda x: os.path.basename(x)

        self.not_reserved_dir = lambda x: x.is_dir() and x.name not in self.RESERVED_DIRS
        self.not_reserved_file = lambda x: x.is_file() and x.name not in self.RESERVED_FILES

        # stores files that are purely containers
        self.containers: set[str] = set()
        self.check_container = lambda x: x not in self.containers

        # dual adjacency list allowing directional parent-child lookups in O(1)
        self.docs: dict[str, ExpDoc] = {}
        self.doc_paths: dict[str, Path] = {}
        self.parent_graph: dict[str, list[str]] = {}
        self.child_graph: dict[str, str] = {}
        self.type_graph: dict[str, list[str]] = {}

        # dict indicating all the special file info
        self.reserved_file_info: dict[str, dict[str, Any]] = {}

        if self.root_dir.exists():
            self.__load_graph(str(self.root_dir))

        self._remote: Optional[Github] = None

    @property
    def remote(self) -> Github:
        """ Lazily initializes the Github client """
        if self._remote is None:
            self._remote = Github(self.auth_checkpoint_path)
        return self._remote

    # Read / Query API

    def get_reserved(self, alias: str) -> dict:
        """ Returns data in special file associated with alias """
        alias = f"{alias}.json"
        if alias in self.reserved_file_info:
            return self.reserved_file_info[alias]

        raise Exception(f"Special file '{alias}' not found in root of experiences directory")

    def get_exp(self, id: str) -> ExpDoc:
        """ Gets a singular experience by id """
        if id in self.docs:
            return self.docs[id]

        raise Exception(f"Experience (id: {id}) not found")

    def get_category(self, category: ExpTypes) -> list[ExpDoc]:
        """ Gets the experiences associated with a specific category """
        if category not in self.type_graph:
            return []
        return [self.docs[doc_id] for doc_id in self.type_graph[category] if doc_id in self.docs]

    def get_parent(self, child_id: str) -> Optional[ExpDoc]:
        """ Gets the parent of the experience """
        if (par := self.child_graph.get(child_id)) in self.docs:
            return self.docs[par]

        return None

    def get_children(self, parent_id: str) -> list[ExpDoc]:
        """ Gets the children of the experience """
        if parent_id in self.parent_graph:
            return [self.docs[doc_id] for doc_id in self.parent_graph[parent_id] if doc_id in self.docs]

        return []

    def reload(self) -> None:
        """ Clears in-memory graphs and reloads from root_dir """
        self.containers.clear()
        self.docs.clear()
        self.doc_paths.clear()
        self.parent_graph.clear()
        self.child_graph.clear()
        self.type_graph.clear()
        self.reserved_file_info.clear()
        if self.root_dir.exists():
            self.__load_graph(str(self.root_dir))

    # Initialize & Update Experience Files

    def init_experiences(
        self,
        first_name: str = "",
        last_name: str = "",
        links: Optional[dict[str, str]] = None,
        skills: Optional[dict[str, list[str]]] = None,
        name: str = "JobJournal",
        overwrite: bool = False,
    ) -> Path:
        """ Initializes an experiences directory with standard reserved JSON files """
        self.root_dir.mkdir(parents=True, exist_ok=True)
        now = str(datetime.now())

        defaults: dict[str, dict[str, Any]] = {
            "meta.json": {
                "type": "meta",
                "name": name,
                "version": self.PARSER_VERSION,
                "date_updated": now,
                "date_created": now,
                "attached_remote": False,
            },
            "profile.json": {
                "type": "profile",
                "first_name": first_name,
                "last_name": last_name,
            },
            "links.json": {"type": "links", **(links or {})},
            "skills.json": {"type": "skills", **(skills or {})},
        }

        for filename, payload in defaults.items():
            file_path = self.root_dir / filename
            if overwrite or not file_path.exists():
                file_path.write_text(json.dumps(payload, indent=4), encoding="utf-8")

        self.reload()
        return self.root_dir

    def update_reserved(self, alias: str, data: dict[str, Any], merge: bool = True) -> dict[str, Any]:
        """ Updates a reserved JSON file (meta, profile, links, skills) in root_dir """
        self.root_dir.mkdir(parents=True, exist_ok=True)
        filename = f"{alias}.json"
        file_path = self.root_dir / filename

        payload: dict[str, Any] = {"type": alias}
        if merge and file_path.exists():
            payload.update(json.loads(file_path.read_text(encoding="utf-8")))
        payload.update(data)
        payload["type"] = alias

        file_path.write_text(json.dumps(payload, indent=4), encoding="utf-8")
        self.reserved_file_info[filename] = payload

        if alias != "meta":
            self._touch_meta_updated()

        return payload

    def upsert_exp(
        self,
        exp_id: str,
        metadata: Meta | dict[str, Any],
        content: str,
        category_path: Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> Path:
        """ Creates or updates an experience markdown file (main.md) in standard frontmatter format """
        if not self.root_dir.exists():
            self.init_experiences()

        if isinstance(metadata, Meta):
            meta_obj = metadata
        else:
            raw_meta = "\n".join(f"{k}: {v}" for k, v in metadata.items() if v is not None)
            meta_obj = Meta(raw_meta)
        formatted = self._format_exp_markdown(meta_obj, content)

        is_new = exp_id not in self.doc_paths
        if not is_new:
            target_file = self.doc_paths[exp_id]
        elif parent_id and parent_id in self.doc_paths:
            target_file = self.doc_paths[parent_id].parent / exp_id / "main.md"
        else:
            folder = (category_path or meta_obj.type).strip("/")
            target_file = self.root_dir / folder / exp_id / "main.md"

        self._atomic_write_text(target_file, formatted)
        self._touch_meta_updated()

        doc = ExpDoc(exp_id, formatted)
        old_doc = self.docs.get(exp_id)
        if old_doc is not None and old_doc.metadata.type != doc.metadata.type:
            old_list = self.type_graph.get(old_doc.metadata.type, [])
            if exp_id in old_list:
                old_list.remove(exp_id)
        self.docs[exp_id] = doc
        self.doc_paths[exp_id] = target_file
        type_list = self.type_graph.setdefault(doc.metadata.type, [])
        if exp_id not in type_list:
            type_list.append(exp_id)

        if is_new:
            parent_key = parent_id if (parent_id and parent_id in self.doc_paths) else target_file.parent.parent.name
            self.child_graph[exp_id] = parent_key
            self.parent_graph.setdefault(parent_key, []).append(exp_id)

        return target_file

    def delete_exp(self, exp_id: str) -> bool:
        """ Deletes an experience directory from disk and reloads memory """
        if exp_id not in self.doc_paths:
            return False

        exp_dir = self.doc_paths[exp_id].parent
        if exp_dir.exists():
            shutil.rmtree(exp_dir)

        self._touch_meta_updated()
        self.reload()
        return True

    # GitHub Authentication & Sync

    def needs_github_auth(self) -> bool:
        """ Returns True if GitHub credentials are missing or expired """
        return self.remote.update_status()

    def authenticate_github(self) -> Generator[DeviceCodeRes | str, None, SuccessAuthStatus]:
        """ Runs GitHub OAuth device flow, yielding DeviceCodeRes and status updates """
        return self.remote.start_auth_flow()

    def sync_to_github(
        self,
        repo: str,
        owner: Optional[str] = None,
        branch: Optional[str] = None,
        commit_message: Optional[str] = None,
        delete_missing: bool = False,
    ) -> UpdateRepoResult:
        """ Pushes the local experiences folder to a GitHub repository """
        result = self.remote.update_github_repo(
            repo=repo,
            folder_path=self.root_dir,
            owner=owner,
            branch=branch,
            commit_message=commit_message,
            delete_missing=delete_missing,
        )
        if (self.root_dir / "meta.json").exists():
            self.update_reserved("meta", {"attached_remote": True})
        return result

    def pull_from_github(
        self,
        repo: str,
        owner: Optional[str] = None,
        ref: Optional[str] = None,
    ) -> Path:
        """ Downloads experiences files from a GitHub repository into root_dir and reloads """
        result = self.remote.read_github_repo(
            repo=repo,
            owner=owner,
            ref=ref,
            recursive=True,
            include_content=True,
        )
        self.root_dir.mkdir(parents=True, exist_ok=True)
        for item in result.items:
            if item.type == "file" and item.content is not None:
                dest = self.root_dir / item.path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(item.content, encoding="utf-8")

        self.reload()
        if (self.root_dir / "meta.json").exists():
            self.update_reserved("meta", {"attached_remote": True})
        return self.root_dir

    # Internal Helpers

    @staticmethod
    def _format_exp_markdown(metadata: Meta, content: str) -> str:
        meta_dict = metadata.model_dump(exclude_none=True)
        frontmatter_lines = [f"{k}: {v}" for k, v in meta_dict.items()]
        frontmatter = "\n".join(frontmatter_lines)
        return f"---\n{frontmatter}\n---\n\n{content.strip()}\n"

    @staticmethod
    def _atomic_write_text(path: Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(content)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, path)
        except Exception:
            try:
                os.unlink(tmp_name)
            except OSError:
                pass
            raise

    def _touch_meta_updated(self) -> None:
        meta_path = self.root_dir / "meta.json"
        if meta_path.exists():
            meta_data = json.loads(meta_path.read_text(encoding="utf-8"))
            meta_data["date_updated"] = str(datetime.now())
            self._atomic_write_text(meta_path, json.dumps(meta_data, indent=4))
            self.reserved_file_info["meta.json"] = meta_data

    def __parse_special_file(self, file) -> None:
        with open(file.path, "r", encoding="utf-8") as f:
            self.reserved_file_info[file.name] = json.load(f)

    def __load_root_graph(self, root_dir: str) -> list[tuple]:
        exp_dirs: list = []

        for i in os.scandir(root_dir):
            if i.is_dir():
                exp_dirs.append(("dir", i.path, None))
            elif not self.not_reserved_file(i):
                self.__parse_special_file(i)

        return exp_dirs

    def __load_graph(self, root_dir: str) -> None:
        stack = self.__load_root_graph(root_dir)
        while len(stack) > 0:
            node_type, path, parent = stack.pop()

            if node_type == "dir":
                is_category: bool = True
                for i in os.scandir(path):
                    if i.is_dir() and self.not_reserved_dir(i):
                        stack.append(("dir", i.path, path))
                    elif i.is_file() and self.not_reserved_file(i) and i.name.endswith(".md") and not i.name.startswith("."):
                        stack.append(("file", i.path, parent))
                        is_category = False

                if is_category:
                    self.containers.add(path)

            elif node_type == "file":
                parent_key = self.get_dir_graph_key(parent)
                if parent_key not in self.parent_graph:
                    self.parent_graph[parent_key] = []

                child_key = self.get_file_graph_key(path)
                self.child_graph[child_key] = parent_key

                with open(path, "r", encoding="utf-8") as file:
                    doc = ExpDoc(child_key, file.read())

                self.docs[child_key] = doc
                self.doc_paths[child_key] = Path(path)

                if doc.metadata.type not in self.type_graph:
                    self.type_graph[doc.metadata.type] = []

                self.type_graph[doc.metadata.type].append(child_key)
                self.parent_graph[parent_key].append(child_key)
