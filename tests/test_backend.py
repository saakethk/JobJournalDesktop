"""Backend characterization and unit tests (no live LLM calls or real user data)."""

from __future__ import annotations

import ast
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from pydantic import SecretStr
from src.backend.ai.agent import DocumentAgent
from src.backend.ai.agent.letter_ops import InsertParagraph, RemoveParagraph, UpdateParagraph
from src.backend.ai.agent.resume_ops import (
    AddExperienceBullet,
    RemoveExperienceBullet,
    ReorderSections,
    UpdateExperienceBullet,
    UpdateSkills,
)
from src.backend.ai.client import LLMClient, ModelConfig
from src.backend.ai.graph import run_resume_graph
from src.backend.ai.ranker import LLMRanker
from src.backend.ai.schemas import Bullet, BulletsOutput, ParsedJobDesc, RankedEntry, RankingOutput, SummaryOutput
from src.backend.api import JobJournalAPI
from src.backend.errors import AIConfigError, AIError, AIRateLimitError
from src.backend.models import (
    ApplicationRecord,
    CoverLetter,
    ExpDoc,
    ExpItem,
    ExpMeta,
    Header,
    Resume,
    Section,
    SkillItem,
)
from src.backend.storage.applications import ApplicationStore
from src.backend.storage.secrets import SecretStore
from src.backend.storage.settings import SettingsStore


class _FakeKeyring:
    def __init__(self, *, fail: bool = False) -> None:
        self.data: dict[tuple[str, str], str] = {}
        self.fail = fail

    def get_password(self, service_name: str, username: str) -> str | None:
        if self.fail:
            raise RuntimeError("no keyring")
        return self.data.get((service_name, username))

    def set_password(self, service_name: str, username: str, password: str) -> None:
        if self.fail:
            raise RuntimeError("no keyring")
        self.data[(service_name, username)] = password

    def delete_password(self, service_name: str, username: str) -> None:
        if self.fail:
            raise RuntimeError("no keyring")
        self.data.pop((service_name, username), None)


class _FakeRawMem:
    def __init__(self, docs: dict[str, ExpDoc], children: dict[str, list[ExpDoc]] | None = None):
        self.docs = docs
        self._children = children or {}
        self._parents: dict[str, ExpDoc] = {}
        for pid, ch_list in self._children.items():
            for ch in ch_list:
                self._parents[ch.id] = docs[pid]

    def get_reserved(self, name: str):
        if name == "profile":
            return {"first_name": "Jane", "last_name": "Doe"}
        if name == "links":
            return {"type": "links", "GitHub": "https://github.com/janedoe"}
        if name == "skills":
            return {"type": "skills", "Languages": ["Python", "SQL"]}
        return {}

    def get_category(self, category: str) -> list[ExpDoc]:
        return [d for d in self.docs.values() if d.metadata.type == category]

    def get_children(self, exp_id: str) -> list[ExpDoc]:
        return self._children.get(exp_id, [])

    def get_parent(self, exp_id: str):
        return self._parents.get(exp_id)


class TestModelsAndPersistence(unittest.TestCase):
    def test_application_round_trip_preserves_unknown_fields(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            db_path = Path(tmp) / "apps.db"
            store = ApplicationStore(db_path)
            rec = ApplicationRecord.model_validate({
                "id": "app_1",
                "company": "Acme",
                "role": "SWE",
                "stage": "Saved",
                "custom_future_field": {"nested": True},
            })
            store.add(rec)

            rec.stage = "Applied"
            store.update(rec)

            reloaded = ApplicationStore(db_path)
            self.assertEqual(len(reloaded.applications), 1)
            self.assertEqual(reloaded.applications[0].stage, "Applied")
            self.assertEqual(
                reloaded.applications[0].model_dump()["custom_future_field"],
                {"nested": True},
            )

            reloaded.add(ApplicationRecord(id="app_2", company="Beta", role="ML"))
            self.assertEqual([a.id for a in ApplicationStore(db_path).applications], ["app_2", "app_1"])

            reloaded.delete("app_1")
            self.assertEqual([a.id for a in ApplicationStore(db_path).applications], ["app_2"])

    def test_settings_stores_secrets_only_in_keychain(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            fake_kr = _FakeKeyring()
            store = SettingsStore(path, secrets=SecretStore(backend=fake_kr))
            store.update({"llm_base_url": "https://api.example.com/v1", "llm_model_name": "m1"})
            self.assertTrue(store.set_secret("llm_api_key", "sk-test"))
            self.assertEqual(store.get_secret("llm_api_key"), "sk-test")
            self.assertNotIn("llm_api_key", json.loads(path.read_text(encoding="utf-8")))

            # Failing keyring keeps secret in session memory only, never on disk.
            fail_path = Path(tmp) / "settings_fail.json"
            fail_store = SettingsStore(fail_path, secrets=SecretStore(backend=_FakeKeyring(fail=True)))
            fail_store.update({"llm_base_url": "https://api.example.com/v1"})
            self.assertFalse(fail_store.set_secret("llm_api_key", "sk-session"))
            self.assertEqual(fail_store.get_secret("llm_api_key"), "sk-session")
            self.assertNotIn("llm_api_key", json.loads(fail_path.read_text(encoding="utf-8")))

    def test_resume_round_trips_plain_json(self) -> None:
        resume = Resume(
            header=Header(name="Jane Doe", links={"Site": "https://example.com"}),
            sections=[
                Section(
                    title="Experience",
                    items=[
                        ExpItem(
                            id="exp_1",
                            title="Engineer",
                            company="Acme",
                            location="Remote",
                            start_date="2024-01",
                            end_date="Present",
                            bullets=["Built APIs"],
                        )
                    ],
                ),
                Section(
                    title="Skills",
                    items=[SkillItem(title="Languages", items=["Python"])],
                ),
            ],
        )
        dumped = resume.to_dict()
        reloaded = Resume.model_validate(dumped)
        self.assertEqual(dumped["sections"][0]["items"][0]["_kind"], "ExpItem")
        self.assertEqual(dumped["sections"][1]["items"][0]["_kind"], "SkillItem")
        self.assertIsInstance(dumped["header"]["links"]["Site"], str)
        self.assertEqual(reloaded.header.name, "Jane Doe")

    def test_api_layering_has_no_flet_or_application_imports(self) -> None:
        backend_dir = Path("src/backend")
        for py_file in backend_dir.rglob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertFalse(alias.name.startswith("flet"), f"flet import in {py_file}")
                        self.assertFalse(alias.name.startswith("src.application"), f"application import in {py_file}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertFalse(node.module.startswith("flet"), f"flet import in {py_file}")
                    self.assertFalse(node.module.startswith("src.application"), f"application import in {py_file}")


class TestEditOpsImmutability(unittest.TestCase):
    def _sample_resume(self) -> Resume:
        return Resume(
            header=Header(name="Jane Doe", links={}),
            sections=[
                Section(
                    title="Experience",
                    items=[
                        ExpItem(
                            id="exp_1",
                            title="SWE",
                            company="Acme",
                            location="NYC",
                            start_date="2024-01",
                            end_date="Present",
                            bullets=["Original bullet"],
                        )
                    ],
                ),
                Section(title="Skills", items=[SkillItem(title="Languages", items=["Python"])]),
            ],
        )

    def test_resume_ops_do_not_mutate_input(self) -> None:
        orig = self._sample_resume()
        updated = UpdateExperienceBullet(
            section_title="Experience",
            item_id="exp_1",
            bullet_index=0,
            new_text="Updated bullet",
        ).apply(orig)
        self.assertEqual(orig.sections[0].items[0].bullets[0], "Original bullet")
        self.assertEqual(updated.sections[0].items[0].bullets[0], "Updated bullet")

        added = AddExperienceBullet(section_title="Experience", item_id="exp_1", text="Second").apply(updated)
        self.assertEqual(len(updated.sections[0].items[0].bullets), 1)
        self.assertEqual(len(added.sections[0].items[0].bullets), 2)

        removed = RemoveExperienceBullet(section_title="Experience", item_id="exp_1", bullet_index=0).apply(added)
        self.assertEqual(removed.sections[0].items[0].bullets, ["Second"])

        reordered = ReorderSections(section_titles=["Skills", "Experience"]).apply(orig)
        self.assertEqual([s.title for s in reordered.sections], ["Skills", "Experience"])
        self.assertEqual([s.title for s in orig.sections], ["Experience", "Skills"])

        skills_up = UpdateSkills(category="Languages", items=["Python", "Go"]).apply(orig)
        self.assertEqual(orig.sections[1].items[0].items, ["Python"])
        self.assertEqual(skills_up.sections[1].items[0].items, ["Python", "Go"])

    def test_letter_ops_do_not_mutate_input(self) -> None:
        orig = CoverLetter(header=Header(name="Jane Doe"), paras=["Dear Hiring Manager,", "Body."])
        updated = UpdateParagraph(index=1, text="Updated body.").apply(orig)
        self.assertEqual(orig.paras[1], "Body.")
        self.assertEqual(updated.paras[1], "Updated body.")

        inserted = InsertParagraph(index=1, text="Intro.").apply(updated)
        self.assertEqual(len(inserted.paras), 3)
        self.assertEqual(len(updated.paras), 2)

        removed = RemoveParagraph(index=1).apply(inserted)
        self.assertEqual(removed.paras, ["Dear Hiring Manager,", "Updated body."])


class TestLLMClientAndAgent(unittest.TestCase):
    def test_env_api_key_is_ignored(self) -> None:
        with patch.dict(os.environ, {"OPENAI_API_KEY": "sk-should-be-ignored"}):
            client = LLMClient(
                ModelConfig(
                    model="gpt-4o-mini",
                    base_url="https://api.openai.com/v1",
                    api_key=SecretStr(""),
                )
            )
            self.assertFalse(client.has_api_key())
            with self.assertRaises(AIConfigError):
                client.structured(ParsedJobDesc, [("human", "hi")])

    def test_failed_agent_run_leaves_document_unchanged(self) -> None:
        client = MagicMock(spec=LLMClient)
        client.has_api_key.return_value = True
        client.tools.side_effect = AIError("boom")
        agent = DocumentAgent(client, lambda: _FakeRawMem({}))
        app = ApplicationRecord(
            id="app_1",
            company="Acme",
            role="SWE",
            resume=self._sample_resume_dict(),
        )
        reply = agent.edit(app, "resume", "Rewrite bullet 0")
        self.assertFalse(reply.changed)
        self.assertIsNone(reply.updated_doc)
        self.assertEqual(app.resume["sections"][0]["items"][0]["bullets"], ["Keep me"])

    def test_ranker_degrades_on_rate_limit_but_raises_on_config_error(self) -> None:
        desc = ParsedJobDesc(job_title="SWE", company="Acme", requirements=["Python"])
        rl_client = MagicMock(spec=LLMClient)
        rl_client.structured.side_effect = AIRateLimitError("429")
        ranker = LLMRanker(rl_client)
        out = ranker.rank_skills(desc, ["Python", "SQL"])
        self.assertEqual([x.skill for x in out], ["Python", "SQL"])

        cfg_client = MagicMock(spec=LLMClient)
        cfg_client.structured.side_effect = AIConfigError("missing key")
        with self.assertRaises(AIConfigError):
            LLMRanker(cfg_client).rank_skills(desc, ["Python", "SQL"])

    def test_concurrency_never_exceeds_two(self) -> None:
        active = 0
        peak = 0
        lock = threading.Lock()

        class _SlowRunnable:
            def invoke(self, _messages):
                nonlocal active, peak
                with lock:
                    active += 1
                    peak = max(peak, active)
                time.sleep(0.05)
                with lock:
                    active -= 1
                return {"parsed": SummaryOutput(summary="ok"), "raw": None, "parsing_error": None}

        class _FakeChat:
            def with_structured_output(self, *_args, **_kwargs):
                return _SlowRunnable()

        client = LLMClient(
            ModelConfig(model="local", base_url="http://localhost:11434/v1", api_key=SecretStr("not-needed")),
            max_concurrency=2,
        )
        client._chat_model = _FakeChat()

        threads = [
            threading.Thread(target=lambda: client.structured(SummaryOutput, [("human", "hi")]))
            for _ in range(6)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertLessEqual(peak, 2)

    @staticmethod
    def _sample_resume_dict() -> dict:
        return Resume(
            header=Header(name="Jane"),
            sections=[
                Section(
                    title="Experience",
                    items=[
                        ExpItem(
                            id="exp_1",
                            title="SWE",
                            company="Acme",
                            location="NYC",
                            start_date="2024-01",
                            end_date="Present",
                            bullets=["Keep me"],
                        )
                    ],
                )
            ],
        ).to_dict()


class TestResumeGraph(unittest.TestCase):
    def test_projects_respect_excluded_work_ids_and_parent(self) -> None:
        work_doc = ExpDoc(
            id="work_1",
            metadata=ExpMeta(type="work", title="SWE Intern", company="Acme", location="NYC", start_date="2024-01", end_date="2024-08"),
            content="Built distributed service.",
        )
        child_proj = ExpDoc(
            id="proj_child",
            metadata=ExpMeta(type="project", title="Child Project", start_date="2024-02", end_date="2024-05"),
            content="Part of work_1.",
        )
        free_proj = ExpDoc(
            id="proj_free",
            metadata=ExpMeta(type="project", title="Standalone Project", start_date="2024-03", end_date="2024-06"),
            content="Independent project.",
        )
        raw_mem = _FakeRawMem(
            docs={"work_1": work_doc, "proj_child": child_proj, "proj_free": free_proj},
            children={"work_1": [child_proj]},
        )

        class _FakeLLM:
            def structured(self, schema, messages, *, step="structured"):
                if schema is BulletsOutput:
                    return BulletsOutput(bullets=[Bullet(bullet="Did work", bullet_format="ACR")])
                if schema is SummaryOutput:
                    return SummaryOutput(summary="Cool standalone project.")
                if schema is RankingOutput:
                    return RankingOutput(rankings=[RankedEntry(index=0, score=0.9), RankedEntry(index=1, score=0.5)])
                raise AssertionError(f"Unexpected schema: {schema}")

        llm = _FakeLLM()
        ranker = LLMRanker(llm)  # type: ignore[arg-type]
        events: list[str] = []
        resume = run_resume_graph(
            llm,  # type: ignore[arg-type]
            ranker,
            raw_mem,
            ParsedJobDesc(job_title="SWE", company="Acme", requirements=["Python"]),
            on_progress=events.append,
            max_concurrency=2,
            recursion_limit=10,
        )
        proj_sec = next(s for s in resume.sections if s.title == "Projects")
        proj_ids = [item.id for item in proj_sec.items]
        self.assertEqual(proj_ids, ["proj_free"])
        self.assertNotIn("proj_child", proj_ids)
        self.assertTrue(events)

    def test_api_raises_without_configured_model(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "apps.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            api.settings_store.secrets = SecretStore(backend=_FakeKeyring())
            api.llm.config = ModelConfig(
                model="gpt-4o-mini",
                base_url="https://api.openai.com/v1",
                api_key=SecretStr(""),
            )
            with self.assertRaises(AIConfigError):
                api.parse_job_description("Software Engineer at Acme")

    def test_prompt_override_and_reset(self) -> None:
        from src.backend.ai.client import load_prompt

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "apps.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            prompts = api.list_prompts()
            self.assertEqual(len(prompts), 8)
            orig = next(p for p in prompts if p["name"] == "job_desc")
            self.assertFalse(orig["is_custom"])

            api.save_prompt("job_desc", "Custom parser instructions")
            self.assertEqual(load_prompt("job_desc"), "Custom parser instructions")
            updated = next(p for p in api.list_prompts() if p["name"] == "job_desc")
            self.assertTrue(updated["is_custom"])

            restored = api.reset_prompt("job_desc")
            self.assertEqual(restored, orig["default_content"])
            self.assertEqual(load_prompt("job_desc"), orig["default_content"])
            after = next(p for p in api.list_prompts() if p["name"] == "job_desc")
            self.assertFalse(after["is_custom"])

    def test_generation_config_persists_and_applies(self) -> None:
        from src.backend.ai.graph import ResumeGenerationConfig

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            api = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "apps.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            defaults = api.get_generation_config()
            self.assertEqual(defaults.experience_max_bullets, 4)
            self.assertEqual(defaults.experience_max_items, 4)

            saved = api.save_generation_config({
                "experience_max_items": 1,
                "experience_max_bullets": 2,
                "extracurriculars_max_items": 0,
                "extracurriculars_max_bullets": 3,
                "projects_max_items": 0,
                "skills_max_per_category": 0,
                "education_max_courses": 1,
            })
            self.assertEqual(saved.experience_max_bullets, 2)

            reloaded = JobJournalAPI(
                settings_path=root / "settings.json",
                apps_path=root / "apps.db",
                auth_path=root / "auth.json",
                output_dir=root / "out",
            )
            cfg = reloaded.get_generation_config()
            self.assertEqual(cfg, saved)

            with self.assertRaises(Exception):
                reloaded.save_generation_config({"experience_max_bullets": 0})

            work_1 = ExpDoc(
                id="work_1",
                metadata=ExpMeta(type="work", title="SWE", company="Acme", location="NYC", start_date="2024-01", end_date="Present"),
                content="Did three things.",
            )
            work_2 = ExpDoc(
                id="work_2",
                metadata=ExpMeta(type="work", title="Intern", company="Beta", location="SF", start_date="2023-01", end_date="2023-08"),
                content="Did other things.",
            )
            extra_1 = ExpDoc(
                id="extra_1",
                metadata=ExpMeta(type="extracurricular", title="Club Lead", start_date="2023-09", end_date="2024-05"),
                content="Led club.",
            )
            edu_1 = ExpDoc(
                id="edu_1",
                metadata=ExpMeta(type="education", title="State U", degree="BS CS", start_date="2020-09", end_date="2024-05"),
                content="",
            )
            course_1 = ExpDoc(id="c1", metadata=ExpMeta(type="course", title="Algorithms"), content="")
            course_2 = ExpDoc(id="c2", metadata=ExpMeta(type="course", title="Systems"), content="")
            proj_1 = ExpDoc(id="p1", metadata=ExpMeta(type="project", title="Proj"), content="Built app.")

            raw_mem = _FakeRawMem(
                docs={"work_1": work_1, "work_2": work_2, "extra_1": extra_1, "edu_1": edu_1, "c1": course_1, "c2": course_2, "p1": proj_1},
                children={"edu_1": [course_1, course_2]},
            )
            raw_mem.get_reserved = lambda name: (
                {"Languages": ["Python", "SQL"]} if name == "skills" else {}
            )

            summary_calls = 0

            class _FakeLLM:
                def structured(self, schema, messages, *, step="structured"):
                    nonlocal summary_calls
                    if schema is BulletsOutput:
                        return BulletsOutput(bullets=[
                            Bullet(bullet="B1", bullet_format="XYZ"),
                            Bullet(bullet="B2", bullet_format="ACR"),
                            Bullet(bullet="B3", bullet_format="PAR"),
                        ])
                    if schema is SummaryOutput:
                        summary_calls += 1
                        return SummaryOutput(summary="Summary")
                    if schema is RankingOutput:
                        return RankingOutput(rankings=[
                            RankedEntry(index=0, score=0.9),
                            RankedEntry(index=1, score=0.5),
                            RankedEntry(index=2, score=0.1),
                        ])
                    raise AssertionError(f"Unexpected schema: {schema}")

            llm = _FakeLLM()
            resume = run_resume_graph(
                llm,  # type: ignore[arg-type]
                LLMRanker(llm),  # type: ignore[arg-type]
                raw_mem,
                ParsedJobDesc(job_title="SWE", company="Acme", requirements=["Python"]),
                generation_config=cfg,
            )
            titles = [s.title for s in resume.sections]
            self.assertEqual(titles, ["Education", "Experience"])
            self.assertEqual(summary_calls, 0)
            exp_sec = next(s for s in resume.sections if s.title == "Experience")
            self.assertEqual(len(exp_sec.items), 1)
            self.assertEqual(len(exp_sec.items[0].bullets), 2)
            edu_sec = next(s for s in resume.sections if s.title == "Education")
            self.assertEqual(len(edu_sec.items[0].relevant_courses), 1)

            reset = reloaded.reset_generation_config()
            self.assertEqual(reset, ResumeGenerationConfig())

    def test_collect_bullets_combines_parent_and_child_context(self) -> None:
        from src.backend.ai.sections import _collect_bullets

        parent = ExpDoc(
            id="work_1",
            metadata=ExpMeta(type="work", title="Data Science Intern", company="Acme", start_date="2025-05", end_date="Present"),
            content="Supported marine analytics.",
        )
        child = ExpDoc(
            id="proj_1",
            metadata=ExpMeta(type="project", title="AIS Pipeline", start_date="2025-06", end_date="2025-08"),
            content="Built DuckDB ETL pipeline.",
        )
        grandchild = ExpDoc(
            id="proj_2",
            metadata=ExpMeta(type="project", title="ZST Streamer", start_date="2025-07", end_date="2025-08"),
            content="Decompressed .zst vessel logs.",
        )
        raw_mem = _FakeRawMem(
            docs={"work_1": parent, "proj_1": child, "proj_2": grandchild},
            children={"work_1": [child], "proj_1": [grandchild, parent]},
        )

        captured_prompts: list[str] = []

        class _FakeLLM:
            def structured(self, schema, messages, *, step="structured"):
                if schema is BulletsOutput:
                    captured_prompts.append(str(messages[-1].content))
                    return BulletsOutput(bullets=[Bullet(bullet="Combined bullet", bullet_format="XYZ")])
                raise AssertionError(f"Unexpected schema: {schema}")

        bullets = _collect_bullets(
            _FakeLLM(),  # type: ignore[arg-type]
            ParsedJobDesc(job_title="DS Intern", company="Acme", requirements=["Python", "DuckDB"]),
            raw_mem,
            parent,
        )
        self.assertEqual(len(captured_prompts), 1)
        prompt = captured_prompts[0]
        self.assertIn("Target Role: DS Intern", prompt)
        self.assertIn("Company: Acme", prompt)
        self.assertIn("Data Science Intern", prompt)
        self.assertIn("Supported marine analytics.", prompt)
        self.assertIn("AIS Pipeline", prompt)
        self.assertIn("Built DuckDB ETL pipeline.", prompt)
        self.assertIn("ZST Streamer", prompt)
        self.assertIn("Decompressed .zst vessel logs.", prompt)
        self.assertEqual([b.bullet for b in bullets], ["Combined bullet"])

    def test_build_projects_avoids_repeating_opening_verbs(self) -> None:
        from src.backend.ai.sections import build_projects

        p1 = ExpDoc(id="p1", metadata=ExpMeta(type="project", title="Alpha"), content="First.")
        p2 = ExpDoc(id="p2", metadata=ExpMeta(type="project", title="Beta"), content="Second.")
        raw_mem = _FakeRawMem(docs={"p1": p1, "p2": p2})
        prompts: list[str] = []

        class _FakeLLM:
            def structured(self, schema, messages, *, step="structured"):
                if schema is RankingOutput:
                    return RankingOutput(rankings=[RankedEntry(index=0, score=0.9), RankedEntry(index=1, score=0.8)])
                if schema is SummaryOutput:
                    prompts.append(str(messages[-1].content))
                    return SummaryOutput(summary="Published a Python library." if len(prompts) == 1 else "Engineered a CLI.")
                raise AssertionError(f"Unexpected schema: {schema}")

        llm = _FakeLLM()
        sec = build_projects(
            ParsedJobDesc(job_title="SWE", company="Acme", requirements=["Python"]),
            raw_mem,
            llm,  # type: ignore[arg-type]
            LLMRanker(llm),  # type: ignore[arg-type]
            excluded_ids=set(),
            max_items=2,
        )
        self.assertIsNotNone(sec)
        self.assertEqual(len(prompts), 2)
        self.assertIn("Target Role: SWE", prompts[0])
        self.assertIn("Company: Acme", prompts[0])
        self.assertNotIn("Avoid opening with:", prompts[0])
        self.assertIn("Avoid opening with: Published", prompts[1])


if __name__ == "__main__":
    unittest.main()
