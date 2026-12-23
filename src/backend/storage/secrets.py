"""OS Keychain secret storage backed by ``keyring`` (no plaintext disk fallback)."""

from __future__ import annotations

import logging
from typing import Optional, Protocol

logger = logging.getLogger(__name__)

DEFAULT_SERVICE = "job-journal"


class KeyringBackend(Protocol):
    """Minimal protocol matching the subset of ``keyring`` we use."""

    def get_password(self, service_name: str, username: str) -> Optional[str]: ...
    def set_password(self, service_name: str, username: str, password: str) -> None: ...
    def delete_password(self, service_name: str, username: str) -> None: ...


class SecretStore:
    """Stores secrets in the OS keychain, falling back to session memory if unavailable."""

    def __init__(
        self,
        service: str = DEFAULT_SERVICE,
        *,
        backend: Optional[KeyringBackend] = None,
    ) -> None:
        self.service = service
        self._backend = backend
        self._memory_fallback: dict[str, str] = {}
        self._unavailable_warned = False

    def _get_backend(self) -> Optional[KeyringBackend]:
        if self._backend is not None:
            return self._backend
        try:
            import keyring

            return keyring
        except ImportError:
            if not self._unavailable_warned:
                logger.warning("keyring package not installed; secrets will stay in memory for this session only.")
                self._unavailable_warned = True
            return None

    def is_persistent(self) -> bool:
        """Returns True when an OS keychain backend is available."""
        return self._get_backend() is not None

    def get(self, name: str) -> str:
        if name in self._memory_fallback:
            return self._memory_fallback[name]
        backend = self._get_backend()
        if backend is None:
            return ""
        try:
            return str(backend.get_password(self.service, name) or "").strip()
        except Exception as exc:
            if not self._unavailable_warned:
                logger.warning("OS keychain unavailable (%s); secrets will stay in memory for this session.", exc)
                self._unavailable_warned = True
            return self._memory_fallback.get(name, "")

    def set(self, name: str, value: str) -> bool:
        """Saves a secret. Returns True if persisted to OS keychain, False if session-only."""
        clean = (value or "").strip()
        if not clean:
            self.delete(name)
            return True

        backend = self._get_backend()
        if backend is None:
            self._memory_fallback[name] = clean
            return False

        try:
            backend.set_password(self.service, name, clean)
            self._memory_fallback.pop(name, None)
            return True
        except Exception as exc:
            if not self._unavailable_warned:
                logger.warning("Failed to store secret in OS keychain (%s); keeping in session memory only.", exc)
                self._unavailable_warned = True
            self._memory_fallback[name] = clean
            return False

    def delete(self, name: str) -> None:
        self._memory_fallback.pop(name, None)
        backend = self._get_backend()
        if backend is None:
            return
        try:
            backend.delete_password(self.service, name)
        except Exception:
            pass
