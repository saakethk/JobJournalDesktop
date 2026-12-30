"""Integration tests for storage validation, folder switching, CRUD, and token usage."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from src.backend.ai.client import LLMClient
from src.backend.api import JobJournalAPI
from src.backend.models import ApplicationRecord
from src.backend.storage.memory import validate_experiences_dir
from src.backend.storage.secrets import SecretStore
from src.backend.storage.settings import SettingsStore


class _MemKeyring:
    def __init__(self) -> None:
        self.store: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, user: str):
        return self.store.get((service, user))

    def set_password(self, service: str, user: str, val: str) -> None:
        self.store[(service, user)] = val

    def delete_password(self, service: str, user: str) -> None:
        self.store.pop((service, user), None)


class TestStorageAndAPI(unittest.TestCase):
    def _make_api(self, root: Path) -> JobJournalAPI:
        exp_dir = root / "experiences"
        settings = root / "settings.json"
        settings.write_text(json.dumps({"experiences_dir": str(exp_dir)}), encoding="utf-8")
        api = JobJournalAPI(
            settings_path=settings,
            apps_path=root / "default_apps" / "applications.db",
            auth_path=root / "auth.json",
            output_dir=root / "out",
        )
        api.settings_store.secrets = SecretStore(backend=_MemKeyring())
        return api

    def test_validate_experiences_dir_cases(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            empty = root / "empty"
            empty.mkdir()
            (empty / ".DS_Store").write_bytes(b"")
            self.assertTrue(validate_experiences_dir(empty))

            bad = root / "bad"
            bad.mkdir()
            (bad / "random.txt").write_text("hello", encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_experiences_dir(bad)

            wrong_type = root / "wrong_type"
            wrong_type.mkdir()
            for name, typ in (
                ("profile.json", "wrong"),
                ("links.json", "links"),
                ("skills.json", "skills"),
                ("meta.json", "meta"),
            ):
                (wrong_type / name).write_text(json.dumps({"type": typ}), encoding="utf-8")
            with self.assertRaises(ValueError):
                validate_experiences_dir(wrong_type)

    def test_set_experiences_dir_initializes_empty_folder(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            fresh = root / "fresh_exp"
            fresh.mkdir()

            count, created = api.set_experiences_dir(fresh)
            self.assertEqual(count, 0)
            self.assertTrue(set(created) >= {"profile.json", "links.json", "skills.json", "meta.json"})
            self.assertFalse(validate_experiences_dir(fresh))

    def test_apps_dir_switching_and_persistence(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            self.assertTrue(api.is_default_apps_dir())

            custom = root / "custom_apps"
            self.assertEqual(api.set_apps_dir(custom), 0)
            self.assertFalse(api.is_default_apps_dir())
            self.assertEqual(api.get_apps_dir(), custom.resolve())

            api.create_application(ApplicationRecord(id="app_1", company="Acme", role="SWE"))
            self.assertEqual(len(api.list_applications()), 1)

            # Re-opening from saved settings.json loads the custom DB.
            reloaded = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "default_apps" / "applications.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            reloaded.settings_store.secrets = SecretStore(backend=_MemKeyring())
            self.assertEqual([a.id for a in reloaded.list_applications()], ["app_1"])

            reloaded.reset_apps_dir()
            self.assertTrue(reloaded.is_default_apps_dir())
            self.assertEqual(reloaded.list_applications(), [])

            file_path = root / "not_a_dir.txt"
            file_path.write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                reloaded.set_apps_dir(file_path)

    def test_profile_links_skills_and_experience_crud(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)

            api.update_profile("Jane", "Doe")
            prof = api.get_profile()
            self.assertEqual(prof["first_name"], "Jane")
            self.assertEqual(prof["last_name"], "Doe")

            api.update_links({"GitHub": "https://github.com/jane", "Empty": "   "})
            links = api.get_links()
            self.assertEqual(links, {"GitHub": "https://github.com/jane"})

            api.update_skills({"Languages": ["Python", "SQL"]})
            self.assertEqual(api.get_skills(), {"Languages": ["Python", "SQL"]})

            exp_id = api.create_experience_id("Acme Intern")
            api.save_experience(
                exp_id,
                {"type": "work", "title": "SWE Intern", "company": "Acme", "start_date": "2024-05", "end_date": "2024-08"},
                "Built backend services.",
            )
            doc = api.get_experience(exp_id)
            self.assertIsNotNone(doc)
            self.assertEqual(doc.metadata.title, "SWE Intern")

            child_id = api.create_experience_id("Sub Project")
            api.save_experience(
                child_id,
                {"type": "project", "title": "Sub Project", "start_date": "2024-06", "end_date": "2024-07"},
                "Worked under Acme.",
                parent_id=exp_id,
            )
            self.assertEqual([c.id for c in api.get_experience_children(exp_id)], [child_id])
            self.assertEqual(api.get_experience_parent(child_id).id, exp_id)

            self.assertTrue(api.delete_experience(child_id))
            self.assertIsNone(api.get_experience(child_id))

    def test_token_usage_persists_and_resets(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings_path = Path(tmp) / "settings.json"
            store = SettingsStore(settings_path, secrets=SecretStore(backend=_MemKeyring()))
            client = LLMClient(settings_store=store)
            client._record_usage("parse_job_desc", {"input_tokens": 100, "output_tokens": 40, "total_tokens": 140})
            client._record_usage("gen_bullets", {"input_tokens": 250, "output_tokens": 80, "total_tokens": 330})

            reloaded = LLMClient(settings_store=store)
            summary = reloaded.get_usage_summary()
            self.assertEqual(summary["calls"], 2)
            self.assertEqual(summary["input_tokens"], 350)
            self.assertEqual(summary["output_tokens"], 120)
            self.assertEqual(summary["total_tokens"], 470)
            self.assertIn("gen_bullets", summary["by_step"])

            reloaded.reset_usage()
            self.assertEqual(reloaded.get_usage_summary()["calls"], 0)
            self.assertNotIn("token_usage", store.load())

    def test_github_settings_persist(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            self.assertEqual(api.get_github_settings(), {"owner": "", "repo": ""})

            api.save_github_settings("  octocat  ", "  JobJournalExperiences  ")
            self.assertEqual(
                api.get_github_settings(),
                {"owner": "octocat", "repo": "JobJournalExperiences"},
            )

            reloaded = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "default_apps" / "applications.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            reloaded.settings_store.secrets = SecretStore(backend=_MemKeyring())
            self.assertEqual(
                reloaded.get_github_settings(),
                {"owner": "octocat", "repo": "JobJournalExperiences"},
            )

            reloaded.save_github_settings("", "")
            self.assertEqual(reloaded.get_github_settings(), {"owner": "", "repo": ""})

    def test_github_autosync_triggers_only_when_linked_and_debounces(self) -> None:
        import threading
        import time

        from src.backend.models import UpdateRepoResult

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "default_apps" / "applications.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
                github_sync_debounce_sec=0.05,
            )
            api.settings_store.secrets = SecretStore(backend=_MemKeyring())
            exp_dir = root / "experiences"
            exp_dir.mkdir()
            api.set_experiences_dir(exp_dir)

            calls: list[tuple[str, str | None]] = []
            done = threading.Event()

            def _fake_sync(repo: str, owner=None):
                calls.append((repo, owner))
                done.set()
                return UpdateRepoResult(
                    up_to_date=False,
                    owner=owner or "octocat",
                    repo=repo,
                    branch="main",
                    updated_files=["profile.json"],
                    deleted_files=[],
                )

            api.memory.sync_to_github = _fake_sync  # type: ignore[method-assign]

            # Not linked yet -> no autosync.
            api.update_profile("Ada", "Lovelace")
            time.sleep(0.12)
            self.assertEqual(calls, [])

            # Auth + repo saved, but remote not attached yet -> no autosync.
            (root / "auth.json").write_text("{}", encoding="utf-8")
            api.save_github_settings("octocat", "JobJournalExperiences")
            api.update_profile("Ada", "Byron")
            time.sleep(0.12)
            self.assertEqual(calls, [])

            # Mark remote attached -> debounced rapid edits collapse into a single sync.
            api.memory.update_reserved("meta", {"attached_remote": True})
            exp_id = api.create_experience_id("Engine")
            api.save_experience(exp_id, {"type": "project", "title": "Engine", "start_date": "2024-01"}, "v1")
            api.save_experience(exp_id, {"type": "project", "title": "Engine", "start_date": "2024-01"}, "v2")
            api.update_links({"GitHub": "https://github.com/octocat"})
            self.assertTrue(done.wait(timeout=2.0))
            time.sleep(0.1)
            self.assertEqual(calls, [("JobJournalExperiences", "octocat")])
            self.assertIn("Auto-synced", api.get_github_sync_status()["message"])

            # Disabling autosync prevents further pushes.
            calls.clear()
            done.clear()
            api.set_github_autosync(False)
            self.assertFalse(api.is_github_autosync_enabled())
            api.update_skills({"Languages": ["Python"]})
            time.sleep(0.12)
            self.assertEqual(calls, [])

    def test_ai_temperature_persists_and_validates(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = self._make_api(root)
            self.assertEqual(api.get_ai_settings()["temperature"], "0.2")

            api.save_ai_settings("http://localhost:11434/v1", "llama3", "", temperature=0.0)
            self.assertEqual(api.llm.temperature, 0.0)

            reloaded = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "default_apps" / "applications.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            reloaded.settings_store.secrets = SecretStore(backend=_MemKeyring())
            self.assertEqual(reloaded.get_ai_settings()["temperature"], "0.0")

            reloaded.save_ai_settings("http://localhost:11434/v1", "llama3", "", temperature=0.65)
            self.assertEqual(reloaded.get_ai_settings()["temperature"], "0.65")

            with self.assertRaises(Exception):
                reloaded.save_ai_settings("http://localhost:11434/v1", "llama3", "", temperature=2.5)


if __name__ == "__main__":
    unittest.main()
