"""Tests for DocumentAgent LangGraph loop, Pydantic ops, LLMClient retries, and text helpers."""

from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace
import unittest

from pydantic import SecretStr

from src.backend.ai.agent import DocumentAgent
from src.backend.ai.agent.letter_ops import ReplaceCoverLetter
from src.backend.ai.agent.resume_ops import (
    AddExperienceItem,
    RemoveItem,
    RemoveSection,
    UpdateEducationCourses,
    UpdateExperienceBullet,
    UpdateProjectSummary,
)
from src.backend.ai.client import LLMClient, ModelConfig
from src.backend.ai.sections import clean_jd_for_llm, extract_deadline
from src.backend.codecs import normalize_cover_letter_paras
from src.backend.errors import AIError
from src.backend.models import (
    ApplicationRecord,
    CoverLetter,
    EducationItem,
    ExpDoc,
    ExpItem,
    ExpMeta,
    Header,
    ProjectItem,
    Resume,
    Section,
)


def _sample_resume() -> Resume:
    return Resume(
        header=Header(name="Jane Doe", links={}),
        sections=[
            Section(
                title="Education",
                items=[
                    EducationItem(
                        id="edu_1",
                        title="UF",
                        degree="BS CS",
                        start_date="2023-08",
                        end_date="2027-05",
                        relevant_courses=["DSA"],
                    )
                ],
            ),
            Section(
                title="Experience",
                items=[
                    ExpItem(
                        id="exp_1",
                        title="SWE Intern",
                        company="Acme",
                        location="NYC",
                        start_date="2024-05",
                        end_date="2024-08",
                        bullets=["Built API"],
                    )
                ],
            ),
            Section(
                title="Projects",
                items=[
                    ProjectItem(
                        id="proj_1",
                        title="Old Summary Proj",
                        start_date="2024-01",
                        end_date="2024-03",
                        summary="Old",
                    )
                ],
            ),
        ],
    )


class TestAgentAndOps(unittest.TestCase):
    def test_multi_step_agent_search_read_and_edit(self) -> None:
        exp = ExpDoc(
            id="exp_1",
            metadata=ExpMeta(type="work", title="SWE Intern", company="Acme", start_date="2024-05", end_date="2024-08"),
            content="Reduced latency by 35% using Redis caching.",
        )
        repo = SimpleNamespace(
            docs={"exp_1": exp},
            get_parent=lambda _id: None,
            get_children=lambda _id: [],
            reserved_file_info={},
        )
        responses = iter([
            SimpleNamespace(tool_calls=[{"name": "SearchExperiences", "args": {"pattern": "Redis"}, "id": "t1"}], content=""),
            SimpleNamespace(tool_calls=[{"name": "GetExperience", "args": {"exp_id": "exp_1"}, "id": "t2"}], content=""),
            SimpleNamespace(
                tool_calls=[
                    {
                        "name": "UpdateExperienceBullet",
                        "args": {"section_title": "Experience", "item_id": "exp_1", "bullet_index": 0, "new_text": "Cut latency by 35% with Redis."},
                        "id": "t3",
                    }
                ],
                content="",
            ),
            SimpleNamespace(tool_calls=[], content="Updated bullet with Redis metric."),
        ])
        llm = SimpleNamespace(has_api_key=lambda: True, tools=lambda _s, _m, step="agent": next(responses))
        agent = DocumentAgent(llm, lambda: repo)  # type: ignore[arg-type]
        app = ApplicationRecord(id="a1", company="Acme", role="SWE", resume=_sample_resume().to_dict())

        reply = agent.edit(app, "resume", "Add Redis metric to Acme bullet")
        self.assertTrue(reply.changed)
        self.assertEqual(reply.message, "Updated bullet with Redis metric.")
        self.assertEqual(reply.updated_doc["sections"][1]["items"][0]["bullets"][0], "Cut latency by 35% with Redis.")

    def test_agent_handles_unknown_tool_and_bad_args_safely(self) -> None:
        responses = iter([
            SimpleNamespace(
                tool_calls=[
                    {"name": "NonExistentTool", "args": {}, "id": "t1"},
                    {"name": "UpdateExperienceBullet", "args": {"section_title": "Experience"}, "id": "t2"},
                ],
                content="",
            ),
            SimpleNamespace(tool_calls=[], content="Could not apply invalid tool calls."),
        ])
        llm = SimpleNamespace(has_api_key=lambda: True, tools=lambda _s, _m, step="agent": next(responses))
        agent = DocumentAgent(llm, lambda: SimpleNamespace(docs={}))  # type: ignore[arg-type]
        app = ApplicationRecord(id="a1", company="Acme", role="SWE", resume=_sample_resume().to_dict())

        reply = agent.edit(app, "resume", "Try broken call")
        self.assertFalse(reply.changed)
        self.assertIsNone(reply.updated_doc)

    def test_agent_stops_at_max_turns(self) -> None:
        calls = 0

        def _infinite_tool(_s, _m, step="agent"):
            nonlocal calls
            calls += 1
            return SimpleNamespace(tool_calls=[{"name": "GetCurrentDocument", "args": {}, "id": f"c{calls}"}], content="")

        llm = SimpleNamespace(has_api_key=lambda: True, tools=_infinite_tool)
        agent = DocumentAgent(llm, lambda: SimpleNamespace(docs={}))  # type: ignore[arg-type]
        app = ApplicationRecord(id="a1", company="Acme", role="SWE", resume=_sample_resume().to_dict())

        reply = agent.edit(app, "resume", "Loop forever")
        self.assertFalse(reply.changed)
        self.assertEqual(calls, 8)
        self.assertIn("maximum", reply.message.lower())

    def test_agent_guard_without_api_key_or_document(self) -> None:
        no_key_llm = SimpleNamespace(has_api_key=lambda: False)
        agent = DocumentAgent(no_key_llm, lambda: SimpleNamespace(docs={}))  # type: ignore[arg-type]
        app = ApplicationRecord(id="a1", company="Acme", role="SWE")
        self.assertFalse(agent.edit(app, "resume", "Edit").changed)

        has_key_llm = SimpleNamespace(has_api_key=lambda: True)
        agent2 = DocumentAgent(has_key_llm, lambda: SimpleNamespace(docs={}))  # type: ignore[arg-type]
        reply = agent2.edit(app, "cover_letter", "Edit")
        self.assertFalse(reply.changed)
        self.assertIn("Generate a cover letter first", reply.message)

    def test_additional_resume_and_letter_ops(self) -> None:
        doc = _sample_resume()

        proj_up = UpdateProjectSummary(item_id="proj_1", summary="New summary").apply(doc)
        self.assertEqual(proj_up.sections[2].items[0].summary, "New summary")
        self.assertEqual(doc.sections[2].items[0].summary, "Old")

        edu_up = UpdateEducationCourses(item_id="edu_1", courses=["OS", "Networks"]).apply(doc)
        self.assertEqual(edu_up.sections[0].items[0].relevant_courses, ["OS", "Networks"])

        extra_doc = ExpDoc(
            id="exp_2",
            metadata=ExpMeta(type="work", title="TA", company="UF", location="FL", start_date="2024-01", end_date="2024-05"),
            content="Taught Python.",
        )
        repo = SimpleNamespace(docs={"exp_2": extra_doc}, get_children=lambda _id: [])
        added = AddExperienceItem(section_title="Experience", exp_id="exp_2", bullets=["Graded labs"]).apply(doc, repo=repo)
        self.assertEqual(len(added.sections[1].items), 2)

        removed_item = RemoveItem(section_title="Experience", item_id="exp_2").apply(added)
        self.assertEqual(len(removed_item.sections[1].items), 1)

        removed_sec = RemoveSection(section_title="Projects").apply(doc)
        self.assertNotIn("Projects", [s.title for s in removed_sec.sections])

        with self.assertRaises(ValueError):
            UpdateExperienceBullet(section_title="Experience", item_id="exp_1", bullet_index=99, new_text="x").apply(doc)

        cl = CoverLetter(header=Header(name="Jane"), paras=["Old"])
        replaced = ReplaceCoverLetter(paragraphs=["Dear Team,", "Hello."]).apply(cl)
        self.assertEqual(replaced.paras, ["Dear Team,", "Hello."])
        with self.assertRaises(ValueError):
            ReplaceCoverLetter(paragraphs=["   "]).apply(cl)


class TestLLMClientRetryAndHelpers(unittest.TestCase):
    def test_structured_retries_once_on_invalid_output(self) -> None:
        attempts = 0

        class _FlakyRunnable:
            def invoke(self, _messages):
                nonlocal attempts
                attempts += 1
                if attempts == 1:
                    return {"parsed": None, "raw": None, "parsing_error": ValueError("bad json")}
                return {"parsed": Header(name="Recovered"), "raw": None, "parsing_error": None}

        class _FakeChat:
            def with_structured_output(self, *_args, **_kwargs):
                return _FlakyRunnable()

        client = LLMClient(
            ModelConfig(model="local", base_url="http://localhost:11434/v1", api_key=SecretStr("not-needed"))
        )
        client._chat_model = _FakeChat()
        result = client.structured(Header, [("human", "hi")])
        self.assertEqual(result.name, "Recovered")
        self.assertEqual(attempts, 2)

    def test_structured_raises_after_two_invalid_outputs(self) -> None:
        class _BadRunnable:
            def invoke(self, _messages):
                return {"parsed": None, "raw": None, "parsing_error": ValueError("bad json")}

        class _FakeChat:
            def with_structured_output(self, *_args, **_kwargs):
                return _BadRunnable()

        client = LLMClient(
            ModelConfig(model="local", base_url="http://localhost:11434/v1", api_key=SecretStr("not-needed"))
        )
        client._chat_model = _FakeChat()
        with self.assertRaises(AIError) as ctx:
            client.structured(Header, [("human", "hi")])
        self.assertEqual(ctx.exception.code, "invalid_output")

    def test_jd_cleaning_and_deadline_extraction(self) -> None:
        raw = "Line 1\n\n\n\nLine 2   " + ("x" * 7000)
        cleaned = clean_jd_for_llm(raw, max_chars=200)
        self.assertEqual(len(cleaned), 200)
        self.assertNotIn("\n\n\n", cleaned)

        self.assertEqual(extract_deadline("Apply by: January 15, 2027"), "2027-01-15")
        self.assertEqual(extract_deadline("Deadline: 2027-03-04"), "2027-03-04")
        self.assertEqual(extract_deadline("Due date: 05/20/2027"), "2027-05-20")
        self.assertEqual(extract_deadline("No date here"), "")

    def test_normalize_cover_letter_paras(self) -> None:
        paras = normalize_cover_letter_paras(["Dear Team, Excited to apply."], sender_name="Jane Doe")
        self.assertEqual(paras[0], "Dear Team,")
        self.assertEqual(paras[1], "Excited to apply.")
        self.assertIn("Jane Doe", paras[-1])

    def test_application_record_labels(self) -> None:
        today_str = date.today().isoformat()
        yesterday_str = (date.today() - timedelta(days=1)).isoformat()
        app_today = ApplicationRecord(id="a1", company="Acme", role="SWE", stage="Saved", created_at=today_str)
        self.assertEqual(app_today.days_ago_label(), "Saved today")

        app_applied = ApplicationRecord(
            id="a2", company="Acme", role="SWE", stage="Applied", date_applied=yesterday_str, deadline="2027-02-01"
        )
        self.assertEqual(app_applied.days_ago_label(), "Applied 1 day ago")
        self.assertEqual(app_applied.deadline_label(), "Due Feb 01, 2027")


if __name__ == "__main__":
    unittest.main()
