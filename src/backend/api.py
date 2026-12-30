"""High-level Backend API facade consumed by the Job Journal frontend."""

from __future__ import annotations

import logging
import threading
from collections.abc import Generator
from pathlib import Path
from typing import Any, Optional

from .ai import (
    LLMClient,
    LLMRanker,
    ParsedJobDesc,
    ResumeGenerationConfig,
    generate_cover_letter_doc,
    run_resume_graph,
)
from .ai import list_prompts as _list_prompts
from .ai import parse_job_description as _parse_jd
from .ai import reset_prompt as _reset_prompt
from .ai import save_prompt as _save_prompt
from .ai import set_prompts_override_dir as _set_prompts_override_dir
from .ai.agent import AgentProtocol, AgentReply, DocumentAgent
from .codecs import extract_resume_exp_ids, slugify
from .errors import AIConfigError, AIError
from .export import export_docx as _export_docx
from .export import export_pdf as _export_pdf
from .export import reveal_in_finder as _reveal_in_finder
from .export.style import AVAILABLE_FONTS, ExportStyle
from .models import (
    ApplicationRecord,
    CoverLetter,
    DocumentMode,
    ExpDoc,
    ProgressCallback,
    Resume,
    UpdateRepoResult,
)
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
from .storage.memory import validate_experiences_dir

logger = logging.getLogger(__name__)


class JobJournalAPI:
    """Flat API surface composing storage, AI generation, agent editing, and exports."""

    def __init__(
        self,
        *,
        settings_path: str | Path = DEFAULT_SETTINGS_PATH,
        apps_path: str | Path = DEFAULT_APPS_PATH,
        auth_path: str | Path = DEFAULT_AUTH_PATH,
        output_dir: str | Path = DEFAULT_OUTPUT_DIR,
        github_sync_debounce_sec: float = 5.0,
    ) -> None:
        self.settings_store = SettingsStore(settings_path)
        _set_prompts_override_dir(self.settings_store.path.parent / "prompts")
        self.auth_path = Path(auth_path)
        self.output_dir = Path(output_dir)
        self._gh_sync_debounce_sec = max(0.0, float(github_sync_debounce_sec))
        self._gh_sync_lock = threading.Lock()
        self._gh_sync_timer: Optional[threading.Timer] = None
        self._gh_sync_running = False
        self._gh_sync_pending = False
        self._gh_sync_status: dict[str, str] = {"state": "idle", "message": ""}

        cfg = self.settings_store.load()
        saved_dir = str(cfg.get("experiences_dir") or "").strip()
        exp_dir = Path(saved_dir).expanduser().resolve() if saved_dir else DEFAULT_EXPERIENCES_DIR.resolve()
        self._is_default_dir = not saved_dir

        self.memory = MemoryStore(root_dir=exp_dir, auth_checkpoint_path=self.auth_path)
        if not exp_dir.exists() or not any((exp_dir / name).exists() for name in MemoryStore.RESERVED_FILES):
            if not self._is_default_dir or str(exp_dir) != str(Path("experiences").resolve()):
                self.memory.init_experiences()

        self._default_apps_path = Path(apps_path).resolve()
        saved_apps_dir = str(cfg.get("apps_dir") or "").strip()
        resolved_apps_path = (
            (Path(saved_apps_dir).expanduser().resolve() / "applications.db")
            if saved_apps_dir
            else self._default_apps_path
        )
        self._is_default_apps_dir = not saved_apps_dir
        self.applications = ApplicationStore(resolved_apps_path)
        self.llm = LLMClient(settings_store=self.settings_store)
        self.ranker = LLMRanker(self.llm)
        self._agent: AgentProtocol = DocumentAgent(self.llm, lambda: self.memory)

    def get_profile(self) -> dict[str, Any]:
        return dict(self.memory.reserved_file_info.get("profile.json", {}))

    def update_profile(self, first_name: str, last_name: str) -> dict[str, Any]:
        result = self.memory.update_reserved(
            "profile",
            {"first_name": first_name.strip(), "last_name": last_name.strip()},
        )
        self._schedule_github_autosync()
        return result

    def get_links(self) -> dict[str, str]:
        raw = self.memory.reserved_file_info.get("links.json", {})
        return {k: str(v) for k, v in raw.items() if k != "type"}

    def update_links(self, links: dict[str, str]) -> dict[str, str]:
        payload = {k: v.strip() for k, v in links.items() if v.strip()}
        saved = self.memory.update_reserved("links", payload, merge=False)
        self._schedule_github_autosync()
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
        self._schedule_github_autosync()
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
        path = self.memory.upsert_exp(
            exp_id=exp_id,
            metadata=metadata,
            content=content,
            category_path=category_path,
            parent_id=parent_id,
        )
        self._schedule_github_autosync()
        return path

    def delete_experience(self, exp_id: str) -> bool:
        deleted = self.memory.delete_exp(exp_id)
        if deleted:
            self._schedule_github_autosync()
        return deleted

    def move_experience_parent(self, exp_id: str, new_parent_id: Optional[str]) -> bool:
        moved = self.memory.move_exp_parent(exp_id, new_parent_id)
        if moved:
            self._schedule_github_autosync()
        return moved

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

    def _ensure_parsed_jd(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
    ) -> ParsedJobDesc:
        if isinstance(app.parsed_job_desc, dict) and app.parsed_job_desc.get("requirements"):
            try:
                return ParsedJobDesc.model_validate(app.parsed_job_desc)
            except Exception:
                pass
        company, role, _, parsed_dict, _ = self.parse_job_description(
            app.job_description or f"{app.role}\n{app.company}",
            on_progress=on_progress,
        )
        if parsed_dict:
            app.parsed_job_desc = parsed_dict
        if company and not app.company:
            app.company = company
        if role and not app.role:
            app.role = role
        if parsed_dict:
            return ParsedJobDesc.model_validate(parsed_dict)
        return ParsedJobDesc(job_title=app.role, company=app.company, requirements=[])

    def parse_job_description(
        self,
        text: str,
        on_progress: ProgressCallback = None,
    ) -> tuple[str, str, str, Optional[dict[str, Any]], bool]:
        raw = (text or "").strip()
        if not raw:
            return "", "", "", None, False
        if not self.llm.has_api_key():
            raise AIConfigError("Connect an AI model in Settings before parsing a job posting.")
        if on_progress is not None:
            on_progress("Parsing job posting with AI...")
        try:
            company, role, deadline, parsed = _parse_jd(self.llm, raw)
            return company, role, deadline, parsed.model_dump(mode="json"), True
        except AIError:
            raise
        except Exception as exc:
            raise AIError(f"Job posting parsing failed: {exc}") from exc

    def generate_resume(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[Resume, str, bool]:
        if not self.memory.docs:
            raise ValueError("Your experiences folder is empty. Add experiences before generating a resume.")
        if not self.llm.has_api_key():
            raise AIConfigError("Connect an AI model in Settings before generating a resume.")

        desc = self._ensure_parsed_jd(app, on_progress)
        resume = run_resume_graph(
            self.llm,
            self.ranker,
            self.memory.raw,
            desc,
            generation_config=self.get_generation_config(),
            on_progress=on_progress,
            max_concurrency=2,
            recursion_limit=10,
        )
        app.resume = resume.to_dict()
        self.applications.update(app)
        return resume, f"Generated tailored resume for {app.company or app.role}.", True

    def generate_cover_letter(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[CoverLetter, str, bool]:
        if not self.memory.docs:
            raise ValueError("Your experiences folder is empty. Add experiences before generating a cover letter.")
        if not self.llm.has_api_key():
            raise AIConfigError("Connect an AI model in Settings before generating a cover letter.")

        desc = self._ensure_parsed_jd(app, on_progress)
        raw_mem = self.memory.raw
        exp_ids = extract_resume_exp_ids(app.resume)
        collected: set[str] = set()
        if exp_ids:
            for exp_id in exp_ids:
                if exp_id in raw_mem.docs:
                    collected.add(exp_id)
                for ch in raw_mem.get_children(exp_id):
                    collected.add(ch.id)
        if not collected:
            top_ranked = self.ranker.rank_exps(desc, list(raw_mem.docs.values()), top_k=6)
            collected.update(r.exp.id for r in top_ranked)
        relevant_docs = [raw_mem.docs[eid] for eid in collected if eid in raw_mem.docs]

        if on_progress is not None:
            on_progress("Drafting tailored cover letter...")
        cl = generate_cover_letter_doc(self.llm, desc, raw_mem, relevant_docs)
        app.cover_letter = cl.to_dict()
        self.applications.update(app)
        return cl, f"Drafted tailored cover letter for {app.company or app.role}.", True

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
        return _export_docx(
            app,
            mode,
            self.output_dir,
            Path(output_path) if output_path else None,
            style=self.get_export_style(),
        )

    def export_pdf(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        output_path: Optional[str | Path] = None,
    ) -> Path:
        return _export_pdf(
            app,
            mode,
            self.output_dir,
            Path(output_path) if output_path else None,
            style=self.get_export_style(),
        )

    def get_available_fonts(self) -> list[str]:
        return list(AVAILABLE_FONTS)

    def get_generation_config(self) -> ResumeGenerationConfig:
        raw = self.settings_store.load().get("generation_config")
        if isinstance(raw, dict):
            try:
                return ResumeGenerationConfig.model_validate(raw)
            except Exception:
                pass
        return ResumeGenerationConfig()

    def save_generation_config(self, payload: dict[str, Any]) -> ResumeGenerationConfig:
        config = ResumeGenerationConfig.model_validate(payload)
        self.settings_store.update({"generation_config": config.model_dump(mode="json")})
        return config

    def reset_generation_config(self) -> ResumeGenerationConfig:
        self.settings_store.update({"generation_config": None})
        return ResumeGenerationConfig()

    def get_export_style(self) -> ExportStyle:
        raw = self.settings_store.load().get("export_style")
        if isinstance(raw, dict):
            try:
                return ExportStyle.model_validate(raw)
            except Exception:
                pass
        return ExportStyle()

    def save_export_style(self, payload: dict[str, Any]) -> ExportStyle:
        style = ExportStyle.model_validate(payload)
        self.settings_store.update({"export_style": style.model_dump(mode="json")})
        return style

    def reset_export_style(self) -> ExportStyle:
        self.settings_store.update({"export_style": None})
        return ExportStyle()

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

        self._cancel_github_autosync()
        self.memory = new_mem
        self._is_default_dir = path == DEFAULT_EXPERIENCES_DIR.resolve()
        if persist:
            self.settings_store.update({"experiences_dir": None if self._is_default_dir else str(path)})
        return len(self.memory.docs), created_files

    def reset_experiences_dir(self, *, persist: bool = True) -> int:
        self._cancel_github_autosync()
        default_dir = DEFAULT_EXPERIENCES_DIR.resolve()
        self.memory = MemoryStore(root_dir=default_dir, auth_checkpoint_path=self.auth_path)
        self._is_default_dir = True
        if persist:
            self.settings_store.update({"experiences_dir": None})
        return len(self.memory.docs)

    def get_apps_dir(self) -> Path:
        return self.applications.path.parent.resolve()

    def is_default_apps_dir(self) -> bool:
        return self._is_default_apps_dir or self.applications.path.resolve() == self._default_apps_path

    def get_apps_dir_display(self) -> tuple[str, str]:
        resolved = self.get_apps_dir()
        home = Path.home()
        try:
            full_display = f"~/{resolved.relative_to(home)}"
        except ValueError:
            full_display = str(resolved)
        return resolved.name or str(resolved), full_display

    def set_apps_dir(self, new_dir: str | Path, *, persist: bool = True) -> int:
        path = Path(new_dir).expanduser().resolve()
        if path.exists() and not path.is_dir():
            raise ValueError("Selected path is not a folder.")
        path.mkdir(parents=True, exist_ok=True)
        db_path = path / "applications.db"
        self.applications = ApplicationStore(db_path)
        self._is_default_apps_dir = db_path.resolve() == self._default_apps_path
        if persist:
            self.settings_store.update({"apps_dir": None if self._is_default_apps_dir else str(path)})
        return len(self.applications.applications)

    def reset_apps_dir(self, *, persist: bool = True) -> int:
        self.applications = ApplicationStore(self._default_apps_path)
        self._is_default_apps_dir = True
        if persist:
            self.settings_store.update({"apps_dir": None})
        return len(self.applications.applications)

    def get_ai_settings(self) -> dict[str, str]:
        return self.llm.get_settings()

    def save_ai_settings(
        self,
        base_url: str,
        model_name: str,
        api_key: str,
        temperature: Optional[float] = None,
    ) -> None:
        self.llm.save_settings(base_url, model_name, api_key, temperature=temperature)
        self.ranker.reset_clients()

    def is_local_endpoint(self, base_url: Optional[str] = None) -> bool:
        return self.llm.is_local_endpoint(base_url)

    def has_api_key(self) -> bool:
        return self.llm.has_api_key()

    def connect_ai_endpoint(self) -> tuple[bool, str]:
        return self.llm.test_connection()

    def get_token_usage(self) -> dict[str, Any]:
        return self.llm.get_usage_summary()

    def reset_token_usage(self) -> None:
        self.llm.reset_usage()

    def list_prompts(self) -> list[dict[str, Any]]:
        return _list_prompts()

    def save_prompt(self, name: str, content: str) -> None:
        _save_prompt(name, content)

    def reset_prompt(self, name: str) -> str:
        return _reset_prompt(name)

    def warmup_llm(self) -> None:
        """Best-effort background warmup of ChatOpenAI so the first parse/edit is snappy."""
        if not self.llm.has_api_key():
            return
        try:
            self.llm._get_chat_model()
        except Exception:
            pass

    def has_github_client_id(self) -> bool:
        return self.memory.has_github_client_id()

    def get_github_auth_state(self) -> tuple[bool, str]:
        return self.memory.github_auth_state()

    def get_github_settings(self) -> dict[str, str]:
        cfg = self.settings_store.load()
        return {
            "owner": str(cfg.get("github_owner") or ""),
            "repo": str(cfg.get("github_repo") or ""),
        }

    def save_github_settings(self, owner: str, repo: str) -> None:
        self.settings_store.update({
            "github_owner": owner.strip() or None,
            "github_repo": repo.strip() or None,
        })

    def is_github_autosync_enabled(self) -> bool:
        return bool(self.settings_store.load().get("github_autosync", True))

    def set_github_autosync(self, enabled: bool) -> None:
        self.settings_store.update({"github_autosync": bool(enabled)})
        if not enabled:
            self._cancel_github_autosync()

    def get_github_sync_status(self) -> dict[str, str]:
        with self._gh_sync_lock:
            return dict(self._gh_sync_status)

    def _github_autosync_target(self) -> Optional[tuple[Optional[str], str]]:
        if not self.is_github_autosync_enabled():
            return None
        if not self.auth_path.exists():
            return None
        if not bool(self.get_memory_meta().get("attached_remote")):
            return None
        gh_cfg = self.get_github_settings()
        repo = gh_cfg["repo"].strip()
        if not repo:
            return None
        owner = gh_cfg["owner"].strip() or None
        return owner, repo

    def _cancel_github_autosync(self) -> None:
        with self._gh_sync_lock:
            timer = self._gh_sync_timer
            self._gh_sync_timer = None
            self._gh_sync_pending = False
        if timer is not None:
            timer.cancel()

    def _schedule_github_autosync(self, *, immediate: bool = False) -> None:
        if self._github_autosync_target() is None:
            return
        delay = 0.0 if immediate else self._gh_sync_debounce_sec
        with self._gh_sync_lock:
            if self._gh_sync_timer is not None:
                self._gh_sync_timer.cancel()
            if self._gh_sync_running:
                self._gh_sync_pending = True
                return
            timer = threading.Timer(delay, self._run_github_autosync)
            timer.daemon = True
            self._gh_sync_timer = timer
            timer.start()

    def _run_github_autosync(self) -> None:
        with self._gh_sync_lock:
            self._gh_sync_timer = None
            if self._gh_sync_running:
                self._gh_sync_pending = True
                return
            target = self._github_autosync_target()
            if target is None:
                return
            self._gh_sync_running = True
            self._gh_sync_pending = False
            self._gh_sync_status = {"state": "syncing", "message": "Auto-syncing to GitHub..."}

        owner, repo = target
        try:
            res = self.memory.sync_to_github(repo=repo, owner=owner)
            if res.up_to_date:
                msg = f"Auto-synced · {res.owner}/{res.repo} ({res.branch}) up to date."
            else:
                msg = f"Auto-synced {res.owner}/{res.repo} ({len(res.updated_files)} updated)."
            new_status = {"state": "idle", "message": msg}
        except Exception as exc:
            logger.warning("GitHub auto-sync failed: %s", exc)
            new_status = {"state": "error", "message": f"Auto-sync failed: {exc}"}

        run_followup = False
        with self._gh_sync_lock:
            self._gh_sync_status = new_status
            self._gh_sync_running = False
            if self._gh_sync_pending:
                self._gh_sync_pending = False
                run_followup = self._github_autosync_target() is not None
        if run_followup:
            self._schedule_github_autosync(immediate=True)

    def authenticate_github(self) -> Generator[Any, None, None]:
        return self.memory.authenticate_github()

    def push_to_github(self, repo: str, owner: Optional[str] = None) -> UpdateRepoResult:
        self._cancel_github_autosync()
        return self.memory.sync_to_github(repo=repo, owner=owner)

    def pull_from_github(self, repo: str, owner: Optional[str] = None) -> Any:
        self._cancel_github_autosync()
        return self.memory.pull_from_github(repo=repo, owner=owner)
