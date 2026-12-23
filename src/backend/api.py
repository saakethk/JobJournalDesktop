"""High-level Backend API facade consumed by the Job Journal frontend."""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any, Optional

from .agent import AgentProtocol, AgentReply, DocumentAgent
from .codecs import slugify
from .export import export_docx as _export_docx, export_pdf as _export_pdf, reveal_in_finder as _reveal_in_finder
from .llm import DocumentGenerator, LLMRanker, LLMClient
from .storage.memory import validate_experiences_dir
from .storage import (
    DEFAULT_APPS_PATH,
    DEFAULT_AUTH_PATH,
    DEFAULT_EXPERIENCES_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SETTINGS_PATH,
    ApplicationStore,
    MemoryStore,
    SettingsStore,
)
from .types import (
    ApplicationRecord,
    CoverLetter,
    DocumentMode,
    ExpDoc,
    ProgressCallback,
    Resume,
    UpdateRepoResult,
)


class JobJournalAPI:
    """Flat API surface composing storage, LLM generation, agent editing, and exports."""

    def __init__(
        self,
        *,
        settings_path: str | Path = DEFAULT_SETTINGS_PATH,
        apps_path: str | Path = DEFAULT_APPS_PATH,
        auth_path: str | Path = DEFAULT_AUTH_PATH,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
    ) -> None:
        self.settings_store = SettingsStore(settings_path)
        self.auth_path = Path(auth_path)
        self.output_dir = Path(output_dir)

        cfg = self.settings_store.load()
        saved_dir = str(cfg.get("experiences_dir") or "").strip()
        exp_dir = Path(saved_dir).expanduser().resolve() if saved_dir else DEFAULT_EXPERIENCES_DIR.resolve()
        self._is_default_dir = not saved_dir

        self.memory = MemoryStore(root_dir=exp_dir, auth_checkpoint_path=self.auth_path)
        if not exp_dir.exists() or not any((exp_dir / name).exists() for name in MemoryStore.RESERVED_FILES):
            if not self._is_default_dir or str(exp_dir) != str(Path("experiences").resolve()):
                self.memory.init_experiences()
        self.applications = ApplicationStore(apps_path)
        self.llm = LLMClient(self.settings_store)
        self.ranker = LLMRanker(self.llm)
        self.generator = DocumentGenerator(self.llm, self.ranker)
        self._agent: AgentProtocol = DocumentAgent(self.llm, lambda: self.memory)

    def get_profile(self) -> dict[str, Any]:
        return dict(self.memory.reserved_file_info.get("profile.json", {}))

    def update_profile(self, first_name: str, last_name: str) -> dict[str, Any]:
        return self.memory.update_reserved(
            "profile",
            {"first_name": first_name.strip(), "last_name": last_name.strip()},
        )

    def get_links(self) -> dict[str, str]:
        raw = self.memory.reserved_file_info.get("links.json", {})
        return {k: str(v) for k, v in raw.items() if k != "type"}

    def update_links(self, links: dict[str, str]) -> dict[str, str]:
        payload = {k: v.strip() for k, v in links.items() if v.strip()}
        saved = self.memory.update_reserved("links", payload, merge=False)
        return {k: str(v) for k, v in saved.items() if k != "type"}

    def get_skills(self) -> dict[str, list[str]]:
        raw = self.memory.reserved_file_info.get("skills.json", {})
        return {
            k: list(v) if isinstance(v, list) else [str(v)]
            for k, v in raw.items()
            if k != "type"
        }

    def update_skills(self, skills: dict[str, list[str]]) -> dict[str, list[str]]:
        saved = self.memory.update_reserved("skills", skills, merge=False)
        return {
            k: list(v) if isinstance(v, list) else [str(v)]
            for k, v in saved.items()
            if k != "type"
        }

    def get_memory_meta(self) -> dict[str, Any]:
        return dict(self.memory.reserved_file_info.get("meta.json", {}))

    def list_experiences(self) -> dict[str, ExpDoc]:
        return self.memory.docs

    def list_top_level_experiences(self) -> list[ExpDoc]:
        return self.memory.top_level_docs()

    def get_experience(self, exp_id: str) -> Optional[ExpDoc]:
        return self.memory.docs.get(exp_id)

    def get_experience_path(self, exp_id: str) -> Optional[Path]:
        return self.memory.doc_paths.get(exp_id)

    def get_all_experience_paths(self) -> dict[str, Path]:
        return self.memory.doc_paths

    def get_experience_parent(self, exp_id: str) -> Optional[ExpDoc]:
        return self.memory.get_parent(exp_id)

    def get_experience_children(self, parent_id: str) -> list[ExpDoc]:
        return self.memory.get_children(parent_id)

    def create_experience_id(self, title: str) -> str:
        return self.memory.unique_exp_id(title)

    def save_experience(
        self,
        exp_id: str,
        metadata: dict[str, Any],
        content: str,
        *,
        category_path: Optional[str] = None,
        parent_id: Optional[str] = None,
    ) -> Path:
        return self.memory.upsert_exp(
            exp_id=exp_id,
            metadata=metadata,
            content=content,
            category_path=category_path,
            parent_id=parent_id,
        )

    def delete_experience(self, exp_id: str) -> bool:
        return self.memory.delete_exp(exp_id)

    def move_experience_parent(self, exp_id: str, new_parent_id: Optional[str]) -> bool:
        return self.memory.move_exp_parent(exp_id, new_parent_id)

    def list_applications(self) -> list[ApplicationRecord]:
        return self.applications.applications

    def get_application(self, app_id: str) -> Optional[ApplicationRecord]:
        return self.applications.get(app_id)

    def create_application(self, record: ApplicationRecord) -> ApplicationRecord:
        return self.applications.add(record)

    def update_application(self, record: ApplicationRecord) -> None:
        self.applications.update(record)

    def delete_application(self, app_id: str) -> None:
        self.applications.delete(app_id)

    def parse_job_description(
        self,
        text: str,
        on_progress: ProgressCallback = None,
    ) -> tuple[str, str, str, Optional[dict[str, Any]], bool]:
        return self.generator.parse_job_description(text, on_progress=on_progress)

    def generate_resume(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[Resume, str, bool]:
        return self.generator.generate_resume(app, self.memory, self.applications, on_progress=on_progress, use_ai=use_ai)

    def generate_cover_letter(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[CoverLetter, str, bool]:
        return self.generator.generate_cover_letter(app, self.memory, self.applications, on_progress=on_progress, use_ai=use_ai)

    @property
    def agent(self) -> AgentProtocol:
        return self._agent

    def edit_document(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        instruction: str,
        *,
        history: Optional[list[dict[str, str]]] = None,
    ) -> AgentReply:
        return self._agent.edit(app, mode, instruction, history=history)

    def suggested_export_filename(self, app: ApplicationRecord, mode: DocumentMode, fmt: str) -> str:
        ext = fmt.lower().lstrip(".")
        return f"{slugify(app.company, 'company')}_{slugify(app.role, 'role')}_{mode}.{ext}"

    def export_docx(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        output_path: Optional[str | Path] = None,
    ) -> Path:
        return _export_docx(app, mode, self.output_dir, Path(output_path) if output_path else None)

    def export_pdf(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        output_path: Optional[str | Path] = None,
    ) -> Path:
        return _export_pdf(app, mode, self.output_dir, Path(output_path) if output_path else None)

    def reveal_in_finder(self, path: Path) -> None:
        _reveal_in_finder(path)

    def get_experiences_dir(self) -> Path:
        return self.memory.root_dir.resolve()

    def is_default_experiences_dir(self) -> bool:
        return self._is_default_dir or self.get_experiences_dir() == DEFAULT_EXPERIENCES_DIR.resolve()

    def get_experiences_dir_display(self) -> tuple[str, str]:
        resolved = self.get_experiences_dir()
        home = Path.home()
        try:
            full_display = f"~/{resolved.relative_to(home)}"
        except ValueError:
            full_display = str(resolved)
        return resolved.name or str(resolved), full_display

    def set_experiences_dir(
        self,
        new_dir: str | Path,
        *,
        persist: bool = True,
        init_if_missing: bool = True,
    ) -> tuple[int, list[str]]:
        path = Path(new_dir).expanduser().resolve()
        if path.exists() and not path.is_dir():
            raise ValueError("Selected path is not a folder.")
        is_empty = True
        if path.exists():
            is_empty = validate_experiences_dir(path)
        else:
            path.mkdir(parents=True, exist_ok=True)

        created_files: list[str] = []
        new_mem = MemoryStore(root_dir=path, auth_checkpoint_path=self.auth_path)
        if is_empty and init_if_missing:
            existed_before = {name for name in MemoryStore.RESERVED_FILES if (path / name).exists()}
            new_mem.init_experiences()
            created_files = sorted(MemoryStore.RESERVED_FILES - existed_before)

        self.memory = new_mem
        self._is_default_dir = path == DEFAULT_EXPERIENCES_DIR.resolve()
        if persist:
            self.settings_store.update({"experiences_dir": None if self._is_default_dir else str(path)})
        return len(self.memory.docs), created_files

    def reset_experiences_dir(self, *, persist: bool = True) -> int:
        default_dir = DEFAULT_EXPERIENCES_DIR.resolve()
        self.memory = MemoryStore(root_dir=default_dir, auth_checkpoint_path=self.auth_path)
        self._is_default_dir = True
        if persist:
            self.settings_store.update({"experiences_dir": None})
        return len(self.memory.docs)

    def get_ai_settings(self) -> dict[str, str]:
        return self.llm.get_settings()

    def save_ai_settings(self, base_url: str, model_name: str, api_key: str) -> None:
        self.llm.save_settings(base_url, model_name, api_key)
        self.ranker.reset_clients()
        self.generator.reset_clients()

    def is_local_endpoint(self, base_url: Optional[str] = None) -> bool:
        return self.llm.is_local_endpoint(base_url)

    def has_api_key(self) -> bool:
        return self.llm.has_api_key()

    def connect_ai_endpoint(self) -> tuple[bool, str]:
        return self.llm.test_connection()

    def warmup_llm(self) -> None:
        """Best-effort background warmup of ChatOpenAI so the first parse/edit is snappy."""
        if not self.llm.has_api_key():
            return
        try:
            self.llm.get_chat_model()
        except Exception:
            pass

    def has_github_client_id(self) -> bool:
        return self.memory.has_github_client_id()

    def get_github_auth_state(self) -> tuple[bool, str]:
        return self.memory.github_auth_state()

    def authenticate_github(self) -> Generator[Any, None, None]:
        return self.memory.authenticate_github()

    def push_to_github(self, repo: str, owner: Optional[str] = None) -> UpdateRepoResult:
        return self.memory.sync_to_github(repo=repo, owner=owner)

    def pull_from_github(self, repo: str, owner: Optional[str] = None) -> Any:
        return self.memory.pull_from_github(repo=repo, owner=owner)
