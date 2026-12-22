"""Application state, persistence, and deep integration with src.memory and src.pipeline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import date, datetime
import html
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Callable, Literal, Optional
import uuid

from dotenv import load_dotenv

from ..memory import Memory
from ..memory.models import ExpDoc
from ..pipeline.ingest.models import ParsedJobDesc
from ..pipeline.pipeline.models import (
    CoverLetter,
    EducationItem,
    ExpItem,
    Header,
    ProjectItem,
    Resume,
    Section,
    SkillItem,
)
from ..pipeline.pipeline.resume import sort_by_date_desc
from ..pipeline.render import Renderer

StageType = Literal["Saved", "Applied", "Interviewing", "Offer"]
STAGES: list[StageType] = ["Saved", "Applied", "Interviewing", "Offer"]
ProgressCallback = Optional[Callable[[str], None]]


def _emit(cb: ProgressCallback, message: str) -> None:
    if cb is not None:
        cb(message)


def _serialize_dt(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


def _deserialize_dt(val: Any) -> Any:
    if isinstance(val, str):
        text = val.strip()
        if text.lower() == "present":
            return "Present"
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y-%m"):
            try:
                return datetime.strptime(text[:19], fmt)
            except ValueError:
                continue
    return val


def fmt_display_date(val: Any) -> str:
    if val is None or val == "":
        return ""
    if isinstance(val, str):
        if val.strip().lower() == "present":
            return "Present"
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y-%m"):
            try:
                return datetime.strptime(val[:19], fmt).strftime("%b %Y")
            except ValueError:
                continue
        return val
    if isinstance(val, (datetime, date)):
        return val.strftime("%b %Y")
    return str(val)


def resume_to_dict(resume: Resume) -> dict[str, Any]:
    sections_data = []
    for sec in resume.sections:
        if sec is None:
            continue
        items_data = []
        for item in sec.items:
            d = asdict(item)
            d["_kind"] = type(item).__name__
            if "start_date" in d:
                d["start_date"] = _serialize_dt(d["start_date"])
            if "end_date" in d:
                d["end_date"] = _serialize_dt(d["end_date"])
            items_data.append(d)
        sections_data.append({"title": sec.title, "items": items_data})
    return {
        "header": {"name": resume.header.name, "links": dict(resume.header.links)},
        "sections": sections_data,
    }


def resume_from_dict(data: dict[str, Any]) -> Resume:
    header = Header(
        name=data["header"]["name"],
        links=dict(data["header"].get("links", {})),
    )
    sections: list[Section] = []
    for sec in data.get("sections", []):
        items: list[Any] = []
        for raw in sec.get("items", []):
            kind = raw.get("_kind")
            payload = {k: v for k, v in raw.items() if k != "_kind"}
            if "start_date" in payload:
                payload["start_date"] = _deserialize_dt(payload["start_date"])
            if "end_date" in payload:
                payload["end_date"] = _deserialize_dt(payload["end_date"])
            if kind == "SkillItem":
                items.append(SkillItem(**payload))
            elif kind == "EducationItem":
                items.append(EducationItem(**payload))
            elif kind == "ExpItem":
                items.append(ExpItem(**payload))
            elif kind == "ProjectItem":
                items.append(ProjectItem(**payload))
        sections.append(Section(title=sec["title"], items=items))
    return Resume(header=header, sections=sections)


def cover_letter_to_dict(cl: CoverLetter) -> dict[str, Any]:
    paras = cl.paras.paras if hasattr(cl.paras, "paras") else list(cl.paras)
    return {
        "header": {"name": cl.header.name, "links": dict(cl.header.links)},
        "paras": [str(p) for p in paras if str(p).strip()],
    }


def cover_letter_from_dict(data: dict[str, Any]) -> CoverLetter:
    header = Header(
        name=data["header"]["name"],
        links=dict(data["header"].get("links", {})),
    )
    return CoverLetter(header=header, paras=list(data.get("paras", [])))


def extract_resume_exp_ids(resume_dict: Optional[dict[str, Any]]) -> list[str]:
    if not resume_dict:
        return []
    ids: list[str] = []
    for sec in resume_dict.get("sections", []):
        for item in sec.get("items", []):
            if item.get("_kind") != "SkillItem" and item.get("id"):
                ids.append(item["id"])
    return ids


@dataclass
class ApplicationRecord:
    id: str
    company: str
    role: str
    stage: StageType = "Saved"
    date_applied: str = ""
    deadline: str = ""
    job_description: str = ""
    notes: str = ""
    created_at: str = field(default_factory=lambda: date.today().isoformat())
    parsed_job_desc: Optional[dict[str, Any]] = None
    resume: Optional[dict[str, Any]] = None
    cover_letter: Optional[dict[str, Any]] = None
    chat_history: list[dict[str, str]] = field(default_factory=list)

    def days_ago_label(self) -> str:
        ref = self.date_applied or self.created_at
        if not ref:
            return "Recently added"
        try:
            dt = datetime.strptime(ref[:10], "%Y-%m-%d").date()
            delta = (date.today() - dt).days
            prefix = "Applied" if self.stage != "Saved" else "Saved"
            if delta <= 0:
                return f"{prefix} today"
            if delta == 1:
                return f"{prefix} 1 day ago"
            return f"{prefix} {delta} days ago"
        except ValueError:
            return ref

    def deadline_label(self) -> Optional[str]:
        text = self.deadline.strip()
        if not text:
            return None
        try:
            formatted = datetime.strptime(text[:10], "%Y-%m-%d").strftime("%b %d, %Y")
            return f"Due {formatted}"
        except ValueError:
            return f"Due {text}"


class ApplicationStore:
    """Persists job applications to a local JSON file."""

    def __init__(self, path: str = "data/applications.json"):
        self.path = Path(path)
        self.applications: list[ApplicationRecord] = []
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self.applications = []
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            valid_fields = set(ApplicationRecord.__dataclass_fields__.keys())
            self.applications = [
                ApplicationRecord(**{k: v for k, v in item.items() if k in valid_fields})
                for item in raw
            ]
        except Exception:
            self.applications = []

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = [asdict(app) for app in self.applications]
        self.path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def get(self, app_id: str) -> Optional[ApplicationRecord]:
        for app in self.applications:
            if app.id == app_id:
                return app
        return None

    def add(self, record: ApplicationRecord) -> ApplicationRecord:
        self.applications.insert(0, record)
        self.save()
        return record

    def update(self, record: ApplicationRecord) -> None:
        for i, item in enumerate(self.applications):
            if item.id == record.id:
                self.applications[i] = record
                break
        self.save()

    def delete(self, app_id: str) -> None:
        self.applications = [a for a in self.applications if a.id != app_id]
        self.save()


def format_display_link(url: str) -> str:
    """Shortens a URL into a crisp single-line label (no scheme, www, or trailing slash)."""
    clean = str(url or "").strip()
    if clean.lower().startswith("mailto:"):
        return clean[7:].strip()
    clean = re.sub(r"^https?://", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"^www\.", "", clean, flags=re.IGNORECASE)
    return clean.rstrip("/")


def normalize_cover_letter_paras(paras: list[str], sender_name: str = "") -> list[str]:
    """Ensures salutation and sign-off are cleanly separated from body paragraphs."""
    out: list[str] = []
    for raw in paras:
        text = str(raw or "").strip()
        if not text:
            continue
        # Separate inline salutation like "Dear Hiring Manager, I am writing..."
        m = re.match(r"^(Dear\s+[^,\n]{1,60},)\s+(.+)$", text, flags=re.DOTALL)
        if m and not out:
            out.append(m.group(1).strip())
            out.append(m.group(2).strip())
        else:
            out.append(text)

    if sender_name.strip() and out:
        tail = out[-1].lower()
        has_signoff = any(
            kw in tail for kw in ("sincerely", "best regards", "warm regards", "regards,", "respectfully", "best,")
        )
        if not has_signoff:
            out.append(f"Sincerely,\n{sender_name.strip()}")
    return out


def _render_resume_html(resume: Resume) -> str:
    links_html = " &nbsp;|&nbsp; ".join(
        f'<a href="{html.escape(str(v))}" style="color:#5C5249;text-decoration:none;">{html.escape(format_display_link(str(v)))}</a>'
        for _, v in resume.header.links.items()
        if v
    )
    parts = [
        f"<h1>{html.escape(resume.header.name)}</h1>",
        f'<p class="links">{links_html}</p>',
    ]
    for sec in resume.sections:
        if not sec.items:
            continue
        parts.append(f"<h2>{html.escape(sec.title)}</h2>")
        for item in sec.items:
            kind = type(item).__name__
            if kind == "ExpItem":
                date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                loc = f" · {html.escape(item.location)}" if getattr(item, "location", "") else ""
                parts.append(
                    f'<p class="item-head"><b>{html.escape(item.company)}</b>, {html.escape(item.title)}{loc} '
                    f'<span class="date">{html.escape(date_str)}</span></p>'
                )
                if item.bullets:
                    parts.append("<ul>" + "".join(f"<li>{html.escape(b)}</li>" for b in item.bullets) + "</ul>")
            elif kind == "ProjectItem":
                date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                parts.append(
                    f'<p class="item-head"><b>{html.escape(item.title)}</b> '
                    f'<span class="date">{html.escape(date_str)}</span></p>'
                )
                if item.summary:
                    parts.append(f"<ul><li>{html.escape(item.summary)}</li></ul>")
            elif kind == "EducationItem":
                date_str = f"{fmt_display_date(item.start_date)} – {fmt_display_date(item.end_date)}"
                parts.append(
                    f'<p class="item-head"><b>{html.escape(item.title)}</b>, {html.escape(item.degree)} '
                    f'<span class="date">{html.escape(date_str)}</span></p>'
                )
                if item.relevant_courses:
                    parts.append(
                        f'<p class="meta"><b>Relevant Coursework:</b> {html.escape(", ".join(item.relevant_courses))}</p>'
                    )
            elif kind == "SkillItem":
                parts.append(
                    f'<p class="skill"><b>{html.escape(item.title)}:</b> {html.escape(", ".join(item.items))}</p>'
                )
    return "\n".join(parts)


def _render_cover_letter_html(cl: CoverLetter) -> str:
    links_html = " &nbsp;|&nbsp; ".join(
        f'<a href="{html.escape(str(v))}" style="color:#5C5249;text-decoration:none;">{html.escape(format_display_link(str(v)))}</a>'
        for _, v in cl.header.links.items()
        if v
    )
    parts = [
        f"<h1>{html.escape(cl.header.name)}</h1>",
        f'<p class="links">{links_html}</p>',
        f'<p class="cl-date">{html.escape(datetime.now().strftime("%B %d, %Y"))}</p>',
    ]
    for p in normalize_cover_letter_paras(list(cl.paras), cl.header.name):
        text = str(p).strip()
        if text:
            parts.append(f'<p class="cl-para">{html.escape(text).replace(chr(10), "<br/>")}</p>')
    return "\n".join(parts)


def _write_html_pdf(body_html: str, out_path: Path, margin: float = 36) -> Path:
    import pymupdf

    css = """
    body { font-family: Helvetica, Arial, sans-serif; color: #211A14; font-size: 9.2pt; line-height: 1.32; }
    h1 { font-size: 18pt; margin: 0 0 2pt 0; color: #211A14; text-align: center; }
    .links { font-size: 8.5pt; color: #5C5249; margin: 0 0 8pt 0; border-bottom: 1.5pt solid #FF8A00; padding-bottom: 5pt; text-align: center; }
    h2 { font-size: 10.5pt; color: #211A14; margin: 9pt 0 3pt 0; border-bottom: 1.2pt solid #FF8A00; padding-bottom: 2pt; }
    .item-head { margin: 4pt 0 1.5pt 0; font-size: 9.2pt; }
    .date { color: #786D64; font-size: 8.3pt; }
    .meta { margin: 1pt 0 3pt 0; font-size: 8.7pt; color: #3D342C; }
    .skill { margin: 1.5pt 0; font-size: 9pt; }
    ul { margin: 1pt 0 3pt 14pt; padding: 0; }
    li { margin: 1pt 0; font-size: 8.9pt; }
    .cl-date { color: #786D64; font-size: 9pt; margin: 8pt 0 10pt 0; }
    .cl-para { font-size: 10pt; line-height: 1.48; margin: 0 0 10pt 0; }
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    mediabox = pymupdf.paper_rect("letter")
    where = mediabox + (margin, margin, -margin, -margin)
    story = pymupdf.Story(html=body_html, user_css=css)
    writer = pymupdf.DocumentWriter(str(out_path))
    more = True
    while more:
        device = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(device)
        writer.end_page()
    writer.close()
    return out_path


class AppState:
    """Shared application state bridging Memory, Pipeline, Renderer, and ApplicationStore."""

    DEFAULT_MEM_DIR = "experiences"

    def __init__(
        self,
        mem_dir: Optional[str] = None,
        apps_path: str = "data/applications.json",
        settings_path: str = "data/settings.json",
    ):
        load_dotenv()
        self.settings_path = Path(settings_path)
        self.settings: dict[str, Any] = self._load_settings()

        if mem_dir is None:
            saved_dir = str(self.settings.get("experiences_dir", "")).strip()
            if saved_dir and Path(saved_dir).is_dir():
                resolved_mem_dir = saved_dir
            else:
                resolved_mem_dir = self.DEFAULT_MEM_DIR
        else:
            resolved_mem_dir = mem_dir

        self.mem = Memory(resolved_mem_dir)
        self.store = ApplicationStore(apps_path)
        self.renderer = Renderer()

        self._pipeline = None
        self._llm = None
        self._llm_config_key: Optional[tuple[str, str, str]] = None

        self.llm_model_name: str = str(
            self.settings.get("llm_model_name")
            or os.environ.get("JOB_JOURNAL_MODEL", "gemini-2.5-flash")
        )
        self.llm_base_url: str = str(
            self.settings.get("llm_base_url")
            or os.environ.get(
                "JOB_JOURNAL_BASE_URL",
                "https://generativelanguage.googleapis.com/v1beta/openai/",
            )
        )
        self.llm_api_key: str = str(self.settings.get("llm_api_key") or "")
        self.llm_provider: str = "local" if self._is_local_endpoint(self.llm_base_url) else "custom"

    def _load_settings(self) -> dict[str, Any]:
        if not self.settings_path.exists():
            return {}
        try:
            data = json.loads(self.settings_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save_settings(self) -> None:
        self.settings_path.parent.mkdir(parents=True, exist_ok=True)
        self.settings_path.write_text(json.dumps(self.settings, indent=2), encoding="utf-8")

    @property
    def experiences_dir(self) -> Path:
        return self.mem.root_dir.resolve()

    def is_default_experiences_dir(self) -> bool:
        try:
            return self.experiences_dir == Path(self.DEFAULT_MEM_DIR).resolve()
        except Exception:
            return False

    def experiences_dir_display(self) -> tuple[str, str]:
        """Returns (short_name, display_path) with home directory shortened to '~'."""
        resolved = self.experiences_dir
        full = str(resolved)
        try:
            home = str(Path.home())
            if full == home:
                full = "~"
            elif full.startswith(home + os.sep):
                full = "~" + full[len(home) :]
        except Exception:
            pass
        return resolved.name or full, full

    def set_experiences_dir(
        self,
        new_dir: str | Path,
        persist: bool = True,
        init_if_missing: bool = True,
    ) -> tuple[int, list[str]]:
        """Switches the active Memory root directory to an empty folder, initializes
        reserved JSON files, and optionally persists the path.

        Raises ValueError if the directory does not exist or is not empty.
        Returns (doc_count, created_reserved_filenames).
        """
        path = Path(new_dir).expanduser().resolve()
        if not path.exists() or not path.is_dir():
            raise ValueError(f"Directory does not exist: {new_dir}")
        entries = [p for p in path.iterdir() if p.name != ".DS_Store"]
        if entries:
            raise ValueError("Please choose an empty folder.")
        created: list[str] = []
        mem = Memory(str(path))
        if init_if_missing:
            missing = sorted(f for f in Memory.RESERVED_FILES if not (path / f).exists())
            if missing:
                mem.init_experiences(overwrite=False)
                created = missing
        self.mem = mem
        self._pipeline = None
        if persist:
            self.settings["experiences_dir"] = str(path)
            self._save_settings()
        return len(self.mem.docs), created

    def reset_experiences_dir(self, persist: bool = True) -> int:
        """Resets the active Memory root directory back to the default 'experiences' folder."""
        default_path = Path(self.DEFAULT_MEM_DIR).resolve()
        self.mem = Memory(str(default_path))
        self._pipeline = None
        if persist and "experiences_dir" in self.settings:
            del self.settings["experiences_dir"]
            self._save_settings()
        return len(self.mem.docs)

    @staticmethod
    def _is_local_endpoint(base_url: str) -> bool:
        low = (base_url or "").lower()
        return any(host in low for host in ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal", "[::1]"))

    def resolve_api_key(self) -> str:
        """Resolves API key solely from user-entered setting, or 'not-needed' for local endpoints."""
        explicit = self.llm_api_key.strip()
        if explicit:
            return explicit
        if self._is_local_endpoint(self.llm_base_url):
            return "not-needed"
        return ""

    def api_key_source_label(self) -> str:
        if self.llm_api_key.strip():
            return "Saved key"
        if self._is_local_endpoint(self.llm_base_url):
            return "Local endpoint"
        return "Missing key"

    def save_ai_settings(self) -> None:
        """Persists OpenAI-compatible endpoint settings to settings.json and resets cached client."""
        self.llm_provider = "local" if self._is_local_endpoint(self.llm_base_url) else "custom"
        self.settings["llm_base_url"] = self.llm_base_url.strip()
        self.settings["llm_model_name"] = self.llm_model_name.strip()
        self.settings["llm_api_key"] = self.llm_api_key.strip()
        self.settings.pop("reranker_model_name", None)
        self._save_settings()
        self.reset_ai_clients()

    def has_api_key(self) -> bool:
        if not self.llm_base_url.strip() or not self.llm_model_name.strip():
            return False
        if self._is_local_endpoint(self.llm_base_url):
            return True
        return bool(self.resolve_api_key())

    def test_llm_connection(self) -> tuple[bool, str]:
        """Performs a minimal request against the configured OpenAI-compatible endpoint."""
        try:
            llm = self._init_llm()
            resp = llm.invoke("Reply with the single word: ok")
            text = (resp.content if hasattr(resp, "content") else str(resp)).strip()
            snippet = (text[:60] + "...") if len(text) > 60 else text
            return True, f"Connected ({self.llm_model_name}): {snippet or 'OK'}"
        except Exception as exc:
            return False, str(exc)

    def has_github_client_id(self) -> bool:
        return bool(os.environ.get("GITHUB_CLIENT_ID", "").strip())

    def github_auth_state(self) -> tuple[bool, str]:
        """Returns (is_connected, status_message)."""
        if not self.has_github_client_id():
            return False, "GITHUB_CLIENT_ID not configured in .env"
        try:
            needs_auth = self.mem.needs_github_auth()
            if needs_auth:
                return False, "Sign in required"
            return True, "Connected"
        except Exception as exc:
            return False, str(exc)

    def reset_ai_clients(self) -> None:
        self._llm = None
        self._pipeline = None
        self._llm_config_key = None

    def _init_llm(self):
        base_url = self.llm_base_url.strip()
        model = self.llm_model_name.strip()
        api_key = self.resolve_api_key()
        if not base_url:
            raise RuntimeError("Base URL is required for the OpenAI-compatible endpoint.")
        if not model:
            raise RuntimeError("Model name is required.")
        if not api_key:
            raise RuntimeError("No API key configured. Enter an API key in Profile → AI Pipeline.")

        cfg_key = (base_url, model, api_key)
        if self._llm is not None and self._llm_config_key == cfg_key:
            return self._llm

        from langchain_openai import ChatOpenAI

        kwargs: dict[str, Any] = {
            "model": model,
            "base_url": base_url,
            "api_key": api_key,
            "temperature": 0,
            "max_retries": 4,
        }
        if "googleapis.com" in base_url.lower():
            from langchain_core.rate_limiters import InMemoryRateLimiter

            kwargs["rate_limiter"] = InMemoryRateLimiter(
                requests_per_second=0.22,
                check_every_n_seconds=0.5,
                max_bucket_size=1,
            )

        self._llm = ChatOpenAI(**kwargs)
        self._llm_config_key = cfg_key
        return self._llm

    def get_pipeline(self, on_progress: ProgressCallback = None):
        if self._pipeline is not None:
            self._pipeline.mem = self.mem
            return self._pipeline
        _emit(on_progress, "Initializing AI writer...")
        llm = self._init_llm()
        reranker_name = os.environ.get("JOB_JOURNAL_RERANKER", "Qwen/Qwen3-Reranker-0.6B")
        _emit(on_progress, f"Loading reranker ({reranker_name})...")
        from sentence_transformers import CrossEncoder
        from ..pipeline import Pipeline

        cross_encoder = CrossEncoder(reranker_name)
        self._pipeline = Pipeline(llm, cross_encoder, mem_dir=str(self.mem.root_dir))
        self._pipeline.mem = self.mem
        return self._pipeline

    def _get_or_parse_jd(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
    ) -> ParsedJobDesc:
        if app.parsed_job_desc:
            try:
                return ParsedJobDesc.model_validate(app.parsed_job_desc)
            except Exception:
                pass
        _emit(on_progress, "Parsing job description requirements...")
        pipe = self.get_pipeline(on_progress=on_progress)
        parsed = pipe.process_job_desc(app.job_description)
        app.parsed_job_desc = parsed.model_dump()
        self.store.update(app)
        return parsed

    def parse_job_description(
        self,
        text: str,
        on_progress: ProgressCallback = None,
    ) -> tuple[str, str, str, Optional[dict[str, Any]], bool]:
        """Returns (company, role, deadline, parsed_job_desc_dict, used_ai)."""
        text = text.strip()
        if not text:
            return "", "", "", None, False

        deadline = _extract_deadline(text)

        if self.has_api_key():
            try:
                _emit(on_progress, "Reading posting with AI...")
                from ..pipeline.ingest import Ingest

                ingest = Ingest(self._init_llm())
                parsed: ParsedJobDesc = ingest.parse(text)
                return (
                    parsed.company.strip(),
                    parsed.job_title.strip(),
                    deadline,
                    parsed.model_dump(),
                    True,
                )
            except Exception:
                pass

        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        role = lines[0][:80] if len(lines) >= 1 else ""
        company = lines[1][:80] if len(lines) >= 2 else ""
        return company, role, deadline, None, False

    def build_fallback_resume(self) -> Resume:
        """Builds a structured Resume directly from Memory without requiring LLM/reranker."""
        profile = self.mem.reserved_file_info.get("profile.json", {})
        links = {
            k: v for k, v in self.mem.reserved_file_info.get("links.json", {}).items() if k != "type"
        }
        full_name = f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip() or "Your Name"
        header = Header(name=full_name, links=links)

        edu_items: list[EducationItem] = []
        for doc in self.mem.get_category("education"):
            courses = [c.metadata.title for c in self.mem.get_children(doc.id)]
            edu_items.append(
                EducationItem(
                    id=doc.id,
                    title=doc.metadata.title,
                    degree=getattr(doc.metadata, "degree", ""),
                    start_date=doc.metadata.start_date,
                    end_date=doc.metadata.end_date or "Present",
                    relevant_courses=courses[:8],
                )
            )

        skills_data = self.mem.reserved_file_info.get("skills.json", {})
        skill_items = [
            SkillItem(title=k, items=list(v))
            for k, v in skills_data.items()
            if k != "type" and isinstance(v, list)
        ]

        def _docs_to_exp_items(category: str) -> list[ExpItem]:
            out: list[ExpItem] = []
            for doc in self.mem.get_category(category):
                bullets: list[str] = []
                for child in self.mem.get_children(doc.id):
                    first_line = _extract_summary_line(child.content)
                    if first_line:
                        bullets.append(f"{child.metadata.title}: {first_line}")
                if not bullets:
                    first_line = _extract_summary_line(doc.content)
                    if first_line:
                        bullets.append(first_line)
                out.append(
                    ExpItem(
                        id=doc.id,
                        title=doc.metadata.title,
                        company=getattr(doc.metadata, "company", doc.metadata.title),
                        location=getattr(doc.metadata, "location", ""),
                        start_date=doc.metadata.start_date,
                        end_date=doc.metadata.end_date or "Present",
                        bullets=bullets[:4],
                    )
                )
            return sort_by_date_desc(out)

        work_items = _docs_to_exp_items("work")
        work_ids = {w.id for w in work_items}

        proj_items: list[ProjectItem] = []
        for doc in self.mem.get_category("project"):
            curr = self.mem.get_parent(doc.id)
            nested_under_work = False
            while curr is not None:
                if curr.id in work_ids:
                    nested_under_work = True
                    break
                curr = self.mem.get_parent(curr.id)
            if not nested_under_work:
                proj_items.append(
                    ProjectItem(
                        id=doc.id,
                        title=doc.metadata.title,
                        start_date=doc.metadata.start_date,
                        end_date=doc.metadata.end_date or "Present",
                        summary=_extract_summary_line(doc.content),
                        link=getattr(doc.metadata, "link", "") or "",
                    )
                )

        ec_items = _docs_to_exp_items("extracurricular")

        sections = [
            Section("Experience", work_items),
            Section("Projects", sort_by_date_desc(proj_items)[:4]),
            Section("Education", sort_by_date_desc(edu_items)),
            Section("Skills", skill_items),
            Section("Extracurriculars", ec_items),
        ]
        return Resume(header=header, sections=[s for s in sections if s.items])

    def generate_resume_for_app(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[Resume, str, bool]:
        """Generates a Resume. Returns (resume, status_message, used_ai)."""
        fallback_note = ""
        if use_ai and self.has_api_key() and app.job_description.strip():
            try:
                parsed = self._get_or_parse_jd(app, on_progress=on_progress)
                pipe = self.get_pipeline(on_progress=on_progress)
                _emit(on_progress, "Ranking experiences and writing tailored bullets...")
                resume = pipe.gen_resume(parsed)
                app.resume = resume_to_dict(resume)
                self.store.update(app)
                return resume, "Tailored resume generated with AI pipeline.", True
            except Exception as exc:
                fallback_note = f"AI pipeline failed ({exc}); built structured resume from local experiences."
        else:
            fallback_note = "Built structured resume from your local experiences."

        _emit(on_progress, "Building structured resume from local experiences...")
        resume = self.build_fallback_resume()
        app.resume = resume_to_dict(resume)
        self.store.update(app)
        return resume, fallback_note, False

    def generate_cover_letter_for_app(
        self,
        app: ApplicationRecord,
        on_progress: ProgressCallback = None,
        use_ai: bool = True,
    ) -> tuple[CoverLetter, str, bool]:
        """Generates a CoverLetter. Returns (cover_letter, status_message, used_ai)."""
        fallback_note = ""
        if use_ai and self.has_api_key() and app.job_description.strip():
            try:
                parsed = self._get_or_parse_jd(app, on_progress=on_progress)
                pipe = self.get_pipeline(on_progress=on_progress)
                exp_ids = extract_resume_exp_ids(app.resume) or list(self.mem.docs.keys())[:6]
                _emit(on_progress, "Drafting tailored cover letter...")
                cl = pipe.gen_cover_letter(parsed, exp_ids)
                app.cover_letter = cover_letter_to_dict(cl)
                self.store.update(app)
                return cl, "Tailored cover letter generated with AI pipeline.", True
            except Exception as exc:
                fallback_note = f"AI pipeline failed ({exc}); created draft cover letter."
        else:
            fallback_note = "Created draft cover letter from your profile."

        _emit(on_progress, "Drafting cover letter from local profile...")
        profile = self.mem.reserved_file_info.get("profile.json", {})
        links = {
            k: v for k, v in self.mem.reserved_file_info.get("links.json", {}).items() if k != "type"
        }
        full_name = f"{profile.get('first_name', '')} {profile.get('last_name', '')}".strip() or "Your Name"
        header = Header(name=full_name, links=links)

        work_docs = self.mem.get_category("work")
        highlight = getattr(work_docs[0].metadata, "company", work_docs[0].metadata.title) if work_docs else "my recent projects"
        paras = [
            f"Dear {app.company or 'Hiring'} Team,",
            (
                f"I am excited to apply for the {app.role or 'open'} role at {app.company or 'your organization'}. "
                f"Through my work at {highlight} and my technical projects, I have focused on building "
                "practical, reliable systems and translating ambiguous requirements into shipped software."
            ),
            (
                f"I would welcome the opportunity to discuss how my background aligns with {app.company or 'your team'}."
            ),
            f"Sincerely,\n{header.name}",
        ]
        cl = CoverLetter(header=header, paras=paras)
        app.cover_letter = cover_letter_to_dict(cl)
        self.store.update(app)
        return cl, fallback_note, False

    def apply_chat_edit(
        self,
        app: ApplicationRecord,
        mode: Literal["resume", "cover_letter"],
        instruction: str,
    ) -> tuple[bool, str]:
        """Applies a user chat instruction to the current Resume or CoverLetter."""
        text = instruction.strip()
        lower = text.lower()

        if mode == "resume":
            if not app.resume:
                self.generate_resume_for_app(app, use_ai=False)
            resume = resume_from_dict(app.resume)

            if "remove skill" in lower or "hide skill" in lower:
                before = len(resume.sections)
                resume.sections = [s for s in resume.sections if s.title.lower() != "skills"]
                if len(resume.sections) < before:
                    app.resume = resume_to_dict(resume)
                    self.store.update(app)
                    return True, "Removed the Skills section from your resume."
                return False, "No Skills section is currently shown."

            if "add skill" in lower:
                if any(s.title.lower() == "skills" for s in resume.sections):
                    return False, "Skills section is already included."
                skills_data = self.mem.reserved_file_info.get("skills.json", {})
                skill_items = [
                    SkillItem(title=k, items=list(v))
                    for k, v in skills_data.items()
                    if k != "type" and isinstance(v, list)
                ]
                if skill_items:
                    resume.sections.append(Section("Skills", skill_items))
                    app.resume = resume_to_dict(resume)
                    self.store.update(app)
                    return True, "Added your Skills section from Profile."
                return False, "No skills found in your Profile yet."

            if any(kw in lower for kw in ("lead with", "move ", "prioritize", "put ")):
                tokens = [
                    t
                    for t in re.findall(r"[a-z0-9]+", lower)
                    if len(t) > 2
                    and t not in {"lead", "with", "work", "move", "first", "prioritize", "put", "top", "the", "my", "section"}
                ]
                for sec in resume.sections:
                    if any(t in sec.title.lower() for t in tokens):
                        resume.sections.remove(sec)
                        resume.sections.insert(0, sec)
                        app.resume = resume_to_dict(resume)
                        self.store.update(app)
                        return True, f"Moved the {sec.title} section to the top."
                    for idx, item in enumerate(sec.items):
                        hay = f"{getattr(item, 'title', '')} {getattr(item, 'company', '')}".lower()
                        if any(t in hay for t in tokens):
                            sec.items.insert(0, sec.items.pop(idx))
                            resume.sections.remove(sec)
                            resume.sections.insert(0, sec)
                            app.resume = resume_to_dict(resume)
                            self.store.update(app)
                            return True, f"Moved {getattr(item, 'company', getattr(item, 'title', 'item'))} to lead your resume."

            if "one page" in lower or "shorten" in lower or "trim" in lower:
                for sec in resume.sections:
                    for item in sec.items:
                        if hasattr(item, "bullets") and len(item.bullets) > 2:
                            item.bullets = item.bullets[:2]
                    if len(sec.items) > 3:
                        sec.items = sec.items[:3]
                app.resume = resume_to_dict(resume)
                self.store.update(app)
                return True, "Trimmed sections to at most 3 items and 2 bullets per role to fit one page."

            if self.has_api_key():
                try:
                    llm = self._init_llm()
                    prompt = (
                        "You are an expert resume editor. Given the JSON of a Resume and the user's request, "
                        "return ONLY valid JSON matching the exact same schema. Keep all `_kind` fields unchanged "
                        "and do not invent facts not already in the resume or job description.\n\n"
                        f"Target role: {app.role} at {app.company}\n"
                        f"User request: {text}\n\n"
                        f"Resume JSON:\n{json.dumps(app.resume, indent=2)}"
                    )
                    resp = llm.invoke(prompt)
                    content = resp.content if hasattr(resp, "content") else str(resp)
                    m = re.search(r"\{.*\}", content, re.DOTALL)
                    if m:
                        updated = json.loads(m.group(0))
                        resume_from_dict(updated)
                        app.resume = updated
                        self.store.update(app)
                        return True, "Updated your resume."
                except Exception as exc:
                    return False, f"AI edit failed: {exc}"

            return False, "Try 'add skills', 'remove skills', 'lead with Cummins', or 'keep to one page' (or configure an LLM in Profile)."

        if not app.cover_letter:
            self.generate_cover_letter_for_app(app, use_ai=False)
        if self.has_api_key():
            try:
                llm = self._init_llm()
                prompt = (
                    "You are a cover letter editor. Given the JSON of a CoverLetter and the user's request, "
                    "return ONLY valid JSON matching the exact same schema (header, paras).\n\n"
                    f"Target role: {app.role} at {app.company}\n"
                    f"User request: {text}\n\n"
                    f"CoverLetter JSON:\n{json.dumps(app.cover_letter, indent=2)}"
                )
                resp = llm.invoke(prompt)
                content = resp.content if hasattr(resp, "content") else str(resp)
                m = re.search(r"\{.*\}", content, re.DOTALL)
                if m:
                    updated = json.loads(m.group(0))
                    cover_letter_from_dict(updated)
                    app.cover_letter = updated
                    self.store.update(app)
                    return True, "Updated your cover letter."
            except Exception as exc:
                return False, f"AI edit failed: {exc}"
        return False, "Configure an LLM in Profile to apply freeform cover letter edits, or click any paragraph to edit it directly."

    # ---- Export ----

    def _safe_slug(self, text: str) -> str:
        return re.sub(r"[^a-zA-Z0-9_-]+", "_", text or "application").strip("_").lower() or "application"

    def export_docx(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"]) -> Path:
        slug = self._safe_slug(app.company)
        if mode == "resume":
            if not app.resume:
                self.generate_resume_for_app(app, use_ai=False)
            obj = resume_from_dict(app.resume)
            out_path = Path("output") / f"{slug}_resume.docx"
            self.renderer.render(obj, out_path)
            return out_path
        if not app.cover_letter:
            self.generate_cover_letter_for_app(app, use_ai=False)
        obj = cover_letter_from_dict(app.cover_letter)
        out_path = Path("output") / f"{slug}_cover_letter.docx"
        self.renderer.render(obj, out_path)
        return out_path

    def export_pdf(self, app: ApplicationRecord, mode: Literal["resume", "cover_letter"]) -> Path:
        slug = self._safe_slug(app.company)
        if mode == "resume":
            if not app.resume:
                self.generate_resume_for_app(app, use_ai=False)
            body = _render_resume_html(resume_from_dict(app.resume))
            return _write_html_pdf(body, Path("output") / f"{slug}_resume.pdf", margin=34)
        if not app.cover_letter:
            self.generate_cover_letter_for_app(app, use_ai=False)
        body = _render_cover_letter_html(cover_letter_from_dict(app.cover_letter))
        return _write_html_pdf(body, Path("output") / f"{slug}_cover_letter.pdf", margin=48)

    @staticmethod
    def reveal_in_finder(path: Path) -> None:
        try:
            subprocess.Popen(["open", "-R", str(path.resolve())])
        except Exception:
            pass

    # ---- Memory / Experience helpers ----

    def unique_exp_id(self, title: str) -> str:
        base = re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_") or "experience"
        if base not in self.mem.docs:
            return base
        idx = 2
        while f"{base}_{idx}" in self.mem.docs:
            idx += 1
        return f"{base}_{idx}"

    def move_exp_parent(self, exp_id: str, new_parent_id: Optional[str]) -> bool:
        """Moves an experience folder on disk to sit under new_parent_id (or top-level category)."""
        if exp_id not in self.mem.doc_paths:
            return False
        doc = self.mem.docs[exp_id]
        src_dir = self.mem.doc_paths[exp_id].parent
        current_parent = self.mem.get_parent(exp_id)
        if (current_parent.id if current_parent else None) == new_parent_id:
            return True

        check_id = new_parent_id
        while check_id is not None:
            if check_id == exp_id:
                raise ValueError("Cannot move an experience inside itself or one of its children.")
            p = self.mem.get_parent(check_id)
            check_id = p.id if p else None

        if new_parent_id is not None:
            if new_parent_id not in self.mem.doc_paths:
                raise ValueError(f"Parent '{new_parent_id}' not found.")
            dest_parent_dir = self.mem.doc_paths[new_parent_id].parent
        else:
            folder_map = {
                "work": "work",
                "education": "education",
                "personal education": "education",
                "extracurricular": "extracurriculars",
                "project": "personal",
                "course": "education",
                "team": "extracurriculars",
            }
            dest_parent_dir = self.mem.root_dir / folder_map.get(doc.metadata.type, doc.metadata.type)

        dest_dir = dest_parent_dir / exp_id
        dest_parent_dir.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src_dir), str(dest_dir))
        self.mem._touch_meta_updated()
        self.mem.reload()
        return True

    def top_level_docs(self) -> list[ExpDoc]:
        return [d for d in self.mem.docs.values() if self.mem.get_parent(d.id) is None]


def _extract_summary_line(markdown_text: str) -> str:
    for line in markdown_text.splitlines():
        clean = line.strip()
        if not clean or clean.startswith("#"):
            continue
        clean = re.sub(r"\[([^\]]+)\]\([^\)]+\)", r"\1", clean)
        clean = re.sub(r"[*_`>]+", "", clean).strip()
        if clean:
            return clean[:200] + ("..." if len(clean) > 200 else "")
    return ""


def _extract_deadline(text: str) -> str:
    m = re.search(
        r"(?:deadline|apply by|closes? on|due)[:\s]+([A-Za-z]+\s+\d{1,2},?\s*\d{0,4}|\d{4}-\d{2}-\d{2})",
        text,
        re.IGNORECASE,
    )
    return m.group(1).strip() if m else ""


def make_id(prefix: str = "app") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:8]}"
