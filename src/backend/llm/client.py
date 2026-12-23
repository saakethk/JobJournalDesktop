"""OpenAI-compatible LLM client management (no environment-variable API key fallback)."""

from __future__ import annotations

from typing import Any, Optional

from ..storage.settings import SettingsStore

_LOCAL_HOSTS = ("localhost", "127.0.0.1", "0.0.0.0", "host.docker.internal", "[::1]")
_DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"
_DEFAULT_MODEL = "gemini-2.5-flash"


class LLMClient:
    """Manages saved OpenAI-compatible endpoint settings and lazy ChatOpenAI creation."""

    def __init__(self, settings_store: SettingsStore):
        self._settings = settings_store
        cfg = self._settings.load()
        self.base_url: str = str(cfg.get("llm_base_url") or _DEFAULT_BASE_URL).strip()
        self.model_name: str = str(cfg.get("llm_model_name") or _DEFAULT_MODEL).strip()
        self.api_key: str = str(cfg.get("llm_api_key") or "").strip()
        self._chat_model: Any = None

    def get_settings(self) -> dict[str, str]:
        return {
            "base_url": self.base_url,
            "model_name": self.model_name,
            "api_key": self.api_key,
        }

    def save_settings(self, base_url: str, model_name: str, api_key: str) -> None:
        self.base_url = base_url.strip()
        self.model_name = model_name.strip()
        self.api_key = api_key.strip()
        self._settings.update({
            "llm_base_url": self.base_url,
            "llm_model_name": self.model_name,
            "llm_api_key": self.api_key,
        })
        self.reset()

    def reset(self) -> None:
        self._chat_model = None

    def is_local_endpoint(self, base_url: Optional[str] = None) -> bool:
        low = (self.base_url if base_url is None else base_url).lower()
        return any(host in low for host in _LOCAL_HOSTS)

    def resolve_api_key(self) -> str:
        if self.api_key.strip():
            return self.api_key.strip()
        return "not-needed" if self.is_local_endpoint() else ""

    def has_api_key(self) -> bool:
        if not self.base_url.strip() or not self.model_name.strip():
            return False
        return bool(self.api_key.strip()) or self.is_local_endpoint()

    def get_chat_model(self) -> Any:
        if self._chat_model is None:
            from langchain_openai import ChatOpenAI

            key = self.resolve_api_key()
            if not key:
                raise RuntimeError("No API key configured. Enter one in Settings -> AI Pipeline.")
            self._chat_model = ChatOpenAI(
                base_url=self.base_url.strip(),
                model=self.model_name.strip(),
                api_key=key,
                temperature=0.2,
                timeout=60,
                max_retries=5,
            )
        return self._chat_model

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
