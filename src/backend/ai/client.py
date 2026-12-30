"""Unified LLMClient owning concurrency, retries, error conversion, and token logging."""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Any, Literal, Optional, Sequence, TypeVar

from langchain_core.messages import BaseMessage, HumanMessage
from pydantic import BaseModel, Field, SecretStr, ValidationError

from ..errors import AIAuthError, AIConfigError, AIError, AIRateLimitError
from ..resources import prompts_dir

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal", "[::1]")
_DEFAULT_BASE_URL = ""
_DEFAULT_MODEL = ""
_DEFAULT_TEMPERATURE = 0.2
_MAX_CONCURRENCY = 2
_MAX_RETRIES = 3

_PROMPT_CACHE: dict[str, str] = {}
_PROMPT_OVERRIDE_DIR: Optional[Path] = None
_PROMPT_LOCK = threading.Lock()

_PROMPT_LABELS: dict[str, tuple[str, str]] = {
    "job_desc": ("Job Description Parser", "Reading"),
    "exp_ranker": ("Experience Ranker", "Ranking"),
    "bullet_ranker": ("Bullet Ranker", "Ranking"),
    "skill_ranker": ("Skill Ranker", "Ranking"),
    "bullet_gen": ("Bullet Generator", "Writing"),
    "summary_gen": ("Project Summary Generator", "Writing"),
    "cover_letter_gen": ("Cover Letter Generator", "Writing"),
    "document_agent": ("Document Editing Agent", "Editing"),
}


def set_prompts_override_dir(path: Optional[Path]) -> None:
    """Configures the writable directory storing user-edited prompt overrides."""
    global _PROMPT_OVERRIDE_DIR
    with _PROMPT_LOCK:
        _PROMPT_OVERRIDE_DIR = Path(path) if path is not None else None
        _PROMPT_CACHE.clear()


def _load_default_prompts() -> dict[str, str]:
    defaults: dict[str, str] = {}
    root = prompts_dir()
    if root.exists():
        for path in sorted(root.rglob("*.prompt")):
            defaults[path.stem] = path.read_text(encoding="utf-8")
    return defaults


def load_prompt(name: str) -> str:
    """Loads a ``.prompt`` template by stem name (user override first, then bundled default)."""
    with _PROMPT_LOCK:
        if name not in _PROMPT_CACHE:
            override_path = _PROMPT_OVERRIDE_DIR / f"{name}.prompt" if _PROMPT_OVERRIDE_DIR else None
            if override_path is not None and override_path.exists():
                _PROMPT_CACHE[name] = override_path.read_text(encoding="utf-8")
            else:
                defaults = _load_default_prompts()
                if name not in defaults:
                    raise FileNotFoundError(f"Prompt '{name}' not found in {prompts_dir()}")
                _PROMPT_CACHE.update(defaults)
        return _PROMPT_CACHE[name]


def list_prompts() -> list[dict[str, Any]]:
    """Returns metadata and active/default text for every editable prompt."""
    defaults = _load_default_prompts()
    with _PROMPT_LOCK:
        override_dir = _PROMPT_OVERRIDE_DIR
    out: list[dict[str, Any]] = []
    ordered_keys = list(_PROMPT_LABELS.keys()) + [k for k in sorted(defaults) if k not in _PROMPT_LABELS]
    for name in ordered_keys:
        if name not in defaults:
            continue
        default_text = defaults[name]
        override_path = override_dir / f"{name}.prompt" if override_dir else None
        is_custom = bool(override_path and override_path.exists())
        active_text = override_path.read_text(encoding="utf-8") if is_custom and override_path else default_text
        label, category = _PROMPT_LABELS.get(name, (name.replace("_", " ").title(), "Other"))
        out.append({
            "name": name,
            "label": label,
            "category": category,
            "content": active_text,
            "default_content": default_text,
            "is_custom": is_custom,
        })
    return out


def save_prompt(name: str, content: str) -> None:
    """Writes a user prompt override atomically and invalidates the prompt cache."""
    defaults = _load_default_prompts()
    if name not in defaults:
        raise ValueError(f"Unknown prompt '{name}'.")
    with _PROMPT_LOCK:
        if _PROMPT_OVERRIDE_DIR is None:
            raise RuntimeError("Prompts override directory is not configured.")
        override_dir = _PROMPT_OVERRIDE_DIR
    from ..storage.settings import atomic_write_text

    atomic_write_text(override_dir / f"{name}.prompt", content)
    with _PROMPT_LOCK:
        _PROMPT_CACHE.pop(name, None)


def reset_prompt(name: str) -> str:
    """Deletes a user prompt override and returns the bundled default text."""
    defaults = _load_default_prompts()
    if name not in defaults:
        raise ValueError(f"Unknown prompt '{name}'.")
    with _PROMPT_LOCK:
        override_path = _PROMPT_OVERRIDE_DIR / f"{name}.prompt" if _PROMPT_OVERRIDE_DIR else None
        if override_path is not None and override_path.exists():
            override_path.unlink()
        _PROMPT_CACHE.pop(name, None)
    return defaults[name]


class ModelConfig(BaseModel):
    """Validated configuration for the single OpenAI-compatible model."""

    model: str
    base_url: str | None = None
    api_key: SecretStr = SecretStr("")
    method: Literal["json_schema", "function_calling", "json_mode"] = "function_calling"
    temperature: float = Field(default=_DEFAULT_TEMPERATURE, ge=0.0, le=2.0)
    timeout: int = 60

    def is_local(self) -> bool:
        low = (self.base_url or "").lower()
        return any(host in low for host in _LOCAL_HOSTS)

    def resolved_api_key(self) -> str:
        raw = self.api_key.get_secret_value().strip()
        if raw:
            return raw
        return "not-needed" if self.is_local() else ""

    def is_configured(self) -> bool:
        if not (self.base_url or "").strip() or not self.model.strip():
            return False
        return bool(self.resolved_api_key())


def _extract_usage(message: Any) -> dict[str, int]:
    meta = getattr(message, "usage_metadata", None)
    if isinstance(meta, dict):
        return {
            "input_tokens": int(meta.get("input_tokens") or 0),
            "output_tokens": int(meta.get("output_tokens") or 0),
            "total_tokens": int(meta.get("total_tokens") or 0),
        }
    resp_meta = getattr(message, "response_metadata", None) or {}
    token_usage = resp_meta.get("token_usage") or {}
    if isinstance(token_usage, dict):
        return {
            "input_tokens": int(token_usage.get("prompt_tokens") or 0),
            "output_tokens": int(token_usage.get("completion_tokens") or 0),
            "total_tokens": int(token_usage.get("total_tokens") or 0),
        }
    return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0}


def _convert_error(exc: Exception) -> AIError:
    if isinstance(exc, AIError):
        return exc
    status = getattr(exc, "status_code", None)
    text = str(exc)
    low = text.lower()
    if status in (401, 403) or "authentication" in low or "invalid api key" in low or "api_key" in low and "invalid" in low:
        return AIAuthError(f"AI authentication failed: {text}")
    if status == 429 or "429" in text or "rate limit" in low or "too many requests" in low:
        return AIRateLimitError(f"AI rate limit reached: {text}")
    if "timeout" in low or "timed out" in low:
        return AIError(f"AI request timed out: {text}", code="timeout", retryable=True)
    return AIError(f"AI request failed: {text}", code="ai_error", retryable=False)


class LLMClient:
    """Single gateway to ChatOpenAI with concurrency cap, retries, and token logging."""

    def __init__(
        self,
        config: Optional[ModelConfig] = None,
        *,
        settings_store: Any = None,
        max_concurrency: int = _MAX_CONCURRENCY,
        max_retries: int = _MAX_RETRIES,
    ) -> None:
        self._settings = settings_store
        self._max_retries = max_retries
        self._semaphore = threading.BoundedSemaphore(max(1, max_concurrency))
        self._lock = threading.Lock()
        self._chat_model: Any = None
        saved_usage = settings_store.load().get("token_usage") if settings_store is not None else None
        self._usage: dict[str, Any] = self._normalize_usage(saved_usage)

        if config is not None:
            self.config = config
        elif settings_store is not None:
            cfg = settings_store.load()
            raw_temp = cfg.get("llm_temperature")
            try:
                saved_temp = float(raw_temp) if raw_temp is not None else _DEFAULT_TEMPERATURE
                if not 0.0 <= saved_temp <= 2.0:
                    saved_temp = _DEFAULT_TEMPERATURE
            except (TypeError, ValueError):
                saved_temp = _DEFAULT_TEMPERATURE
            self.config = ModelConfig(
                base_url=str(cfg.get("llm_base_url") or _DEFAULT_BASE_URL).strip(),
                model=str(cfg.get("llm_model_name") or _DEFAULT_MODEL).strip(),
                api_key=SecretStr(settings_store.get_secret("llm_api_key")),
                temperature=saved_temp,
            )
        else:
            self.config = ModelConfig(
                base_url=_DEFAULT_BASE_URL,
                model=_DEFAULT_MODEL,
                api_key=SecretStr(""),
            )

    @staticmethod
    def _normalize_usage(raw: Any) -> dict[str, Any]:
        if not isinstance(raw, dict):
            return {"input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "calls": 0, "by_step": {}}
        by_step = raw.get("by_step") if isinstance(raw.get("by_step"), dict) else {}
        return {
            "input_tokens": int(raw.get("input_tokens") or 0),
            "output_tokens": int(raw.get("output_tokens") or 0),
            "total_tokens": int(raw.get("total_tokens") or 0),
            "calls": int(raw.get("calls") or 0),
            "by_step": dict(by_step),
        }

    def _record_usage(self, step: str, usage: dict[str, int]) -> None:
        in_tok = int(usage.get("input_tokens") or 0)
        out_tok = int(usage.get("output_tokens") or 0)
        tot_tok = int(usage.get("total_tokens") or (in_tok + out_tok))
        with self._lock:
            self._usage["input_tokens"] += in_tok
            self._usage["output_tokens"] += out_tok
            self._usage["total_tokens"] += tot_tok
            self._usage["calls"] += 1
            step_stats = dict(self._usage["by_step"].get(step) or {"calls": 0, "total_tokens": 0})
            step_stats["calls"] = int(step_stats.get("calls") or 0) + 1
            step_stats["total_tokens"] = int(step_stats.get("total_tokens") or 0) + tot_tok
            self._usage["by_step"][step] = step_stats
            snapshot = {
                "input_tokens": self._usage["input_tokens"],
                "output_tokens": self._usage["output_tokens"],
                "total_tokens": self._usage["total_tokens"],
                "calls": self._usage["calls"],
                "by_step": dict(self._usage["by_step"]),
            }
        if self._settings is not None:
            self._settings.update({"token_usage": snapshot})

    def get_usage_summary(self) -> dict[str, Any]:
        with self._lock:
            return {
                "input_tokens": self._usage["input_tokens"],
                "output_tokens": self._usage["output_tokens"],
                "total_tokens": self._usage["total_tokens"],
                "calls": self._usage["calls"],
                "by_step": dict(self._usage["by_step"]),
            }

    def reset_usage(self) -> None:
        with self._lock:
            self._usage = self._normalize_usage(None)
        if self._settings is not None:
            self._settings.update({"token_usage": None})

    @property
    def base_url(self) -> str:
        return self.config.base_url or ""

    @property
    def model_name(self) -> str:
        return self.config.model

    @property
    def api_key(self) -> str:
        return self.config.api_key.get_secret_value()

    @property
    def temperature(self) -> float:
        return self.config.temperature

    def get_settings(self) -> dict[str, str]:
        return {
            "base_url": self.base_url,
            "model_name": self.model_name,
            "api_key": self.api_key,
            "temperature": str(self.temperature),
        }

    def save_settings(
        self,
        base_url: str,
        model_name: str,
        api_key: str,
        temperature: Optional[float] = None,
    ) -> None:
        clean_url = base_url.strip()
        clean_model = model_name.strip()
        secret = SecretStr(api_key.strip())
        resolved_temp = self.config.temperature if temperature is None else float(temperature)
        self.config = ModelConfig(
            base_url=clean_url,
            model=clean_model,
            api_key=secret,
            method=self.config.method,
            temperature=resolved_temp,
            timeout=self.config.timeout,
        )
        if self._settings is not None:
            self._settings.update({
                "llm_base_url": clean_url,
                "llm_model_name": clean_model,
                "llm_temperature": self.config.temperature,
            })
            self._settings.set_secret("llm_api_key", secret.get_secret_value())
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._chat_model = None

    def is_local_endpoint(self, base_url: Optional[str] = None) -> bool:
        if base_url is None:
            return self.config.is_local()
        low = base_url.lower()
        return any(host in low for host in _LOCAL_HOSTS)

    def resolve_api_key(self) -> str:
        return self.config.resolved_api_key()

    def has_api_key(self) -> bool:
        return self.config.is_configured()

    def _get_chat_model(self) -> Any:
        with self._lock:
            if self._chat_model is None:
                from langchain_openai import ChatOpenAI

                key = self.config.resolved_api_key()
                if not key or not (self.config.base_url or "").strip() or not self.config.model.strip():
                    raise AIConfigError("No API key configured. Enter one in Settings -> AI Pipeline.")
                # Explicit base_url and api_key prevent reading environment variables.
                self._chat_model = ChatOpenAI(
                    base_url=self.config.base_url.strip(),
                    model=self.config.model.strip(),
                    api_key=key,
                    temperature=self.config.temperature,
                    timeout=self.config.timeout,
                    max_retries=self._max_retries,
                )
            return self._chat_model

    def structured(
        self,
        schema: type[T],
        messages: Sequence[BaseMessage | tuple[str, str]],
        *,
        step: str = "structured",
    ) -> T:
        """Invokes the model for a validated Pydantic output, retrying once if output is invalid."""
        if not self.has_api_key():
            raise AIConfigError("Connect an AI model in Settings before running AI features.")

        chat = self._get_chat_model()
        method = self.config.method
        msg_list: list[Any] = list(messages)
        if method == "json_mode":
            schema_hint = json.dumps(schema.model_json_schema(), ensure_ascii=False)
            msg_list.append(HumanMessage(content=f"Respond with valid JSON matching this schema:\n{schema_hint}"))

        runnable = chat.with_structured_output(schema, method=method, include_raw=True)
        last_parse_err: Optional[Exception] = None

        for attempt in range(2):
            with self._semaphore:
                try:
                    raw_result = runnable.invoke(msg_list)
                except Exception as exc:
                    raise _convert_error(exc) from exc

            if isinstance(raw_result, dict):
                raw_msg = raw_result.get("raw")
                parsed = raw_result.get("parsed")
                parse_err = raw_result.get("parsing_error")
            else:
                raw_msg = None
                parsed = raw_result
                parse_err = None

            if raw_msg is not None:
                usage = _extract_usage(raw_msg)
                self._record_usage(step, usage)
                logger.info(
                    "llm step=%s model=%s attempt=%d tokens=%s",
                    step,
                    self.config.model,
                    attempt + 1,
                    usage,
                )

            if parse_err is None and parsed is not None:
                if isinstance(parsed, schema):
                    return parsed
                try:
                    return schema.model_validate(parsed)
                except ValidationError as exc:
                    parse_err = exc

            last_parse_err = parse_err or ValueError("Model returned empty structured output.")
            logger.warning("Structured output invalid for step=%s (attempt %d): %s", step, attempt + 1, last_parse_err)
            if attempt == 0:
                msg_list = [
                    *msg_list,
                    HumanMessage(
                        content=(
                            f"Your previous output could not be validated ({last_parse_err}). "
                            "Return strictly valid output matching the requested schema."
                        )
                    ),
                ]

        raise AIError(
            f"Structured output validation failed for {step}: {last_parse_err}",
            code="invalid_output",
            retryable=True,
        )

    def tools(
        self,
        tool_schemas: Sequence[Any],
        messages: Sequence[BaseMessage | tuple[str, str]],
        *,
        step: str = "agent",
    ) -> Any:
        """Invokes the model with tool schemas attached, respecting concurrency and error conversion."""
        if not self.has_api_key():
            raise AIConfigError("Connect an AI model in Settings before using the editing agent.")

        chat = self._get_chat_model().bind_tools(list(tool_schemas))
        with self._semaphore:
            try:
                response = chat.invoke(list(messages))
            except Exception as exc:
                raise _convert_error(exc) from exc

        usage = _extract_usage(response)
        self._record_usage(step, usage)
        logger.info("llm step=%s model=%s tokens=%s", step, self.config.model, usage)
        return response

    def test_connection(self) -> tuple[bool, str]:
        if not self.base_url.strip():
            return False, "Enter a Base URL."
        if not self.model_name.strip():
            return False, "Enter a model name."
        key = self.resolve_api_key()
        if not key:
            return False, "Enter an API key for this endpoint."
        try:
            from openai import OpenAI

            client = OpenAI(
                base_url=self.base_url.strip(),
                api_key=key,
                timeout=15.0,
                max_retries=0,
            )
            resp = client.chat.completions.create(
                model=self.model_name.strip(),
                messages=[{"role": "user", "content": "Reply with OK."}],
                max_tokens=8,
            )
            sample = (resp.choices[0].message.content or "OK").strip()
            return True, f"Connected ({self.model_name.strip()}): {sample[:40]}"
        except Exception as exc:
            return False, f"Connection failed: {exc}"
