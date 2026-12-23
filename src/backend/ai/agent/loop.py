"""Plain 8-turn document editing agent loop using LLMClient.tools() and Pydantic ops."""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from typing import Any, Callable, Optional, Protocol, runtime_checkable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from pydantic import BaseModel, ValidationError

from ...errors import AIError
from ...models import ApplicationRecord, CoverLetter, DocumentMode, Resume
from ..client import LLMClient
from .letter_ops import LETTER_OPS
from .library_ops import GetCurrentDocument, GetJobContext, READ_OPS
from .resume_ops import RESUME_OPS

logger = logging.getLogger(__name__)

_MAX_TURNS = 8


@dataclass
class AgentReply:
    """Result returned by a document-editing agent turn."""

    changed: bool
    message: str
    updated_doc: Optional[dict[str, Any]] = None


@runtime_checkable
class AgentProtocol(Protocol):
    """Contract for conversational agents that edit a generated resume or cover letter."""

    def edit(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        instruction: str,
        *,
        history: Optional[list[dict[str, str]]] = None,
    ) -> AgentReply: ...

    def reset(self) -> None: ...


def _extract_text(content: Any) -> str:
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts = []
        for chunk in content:
            if isinstance(chunk, str):
                parts.append(chunk)
            elif isinstance(chunk, dict) and chunk.get("type") == "text":
                parts.append(str(chunk.get("text", "")))
        return "\n".join(parts).strip()
    return str(content or "").strip()


def _summarize_doc_outline(mode: DocumentMode, doc: Resume | CoverLetter) -> str:
    if mode == "resume" and isinstance(doc, Resume):
        lines = [f"Header: {doc.header.name}"]
        for sec in doc.sections:
            summary = ", ".join(
                f"{getattr(item, 'id', None) or item.title} ({len(item.bullets)} bullets)"
                if hasattr(item, "bullets")
                else str(getattr(item, "id", None) or item.title)
                for item in sec.items
            )
            lines.append(f"- {sec.title}: {summary or '(empty)'}")
        return "\n".join(lines)

    if isinstance(doc, CoverLetter):
        lines = [f"Header: {doc.header.name}", f"Paragraphs ({len(doc.paras)}):"]
        for idx, para in enumerate(doc.paras):
            preview = " ".join(str(para).split())[:90]
            lines.append(f"  [{idx}] {preview}")
        return "\n".join(lines)
    return ""


class DocumentAgent:
    """Editing agent powered by plain Pydantic read/edit operations."""

    def __init__(self, llm: LLMClient, get_memory: Callable[[], Any]) -> None:
        self._llm = llm
        self._get_memory = get_memory

    def reset(self) -> None:
        return None

    def edit(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        instruction: str,
        *,
        history: Optional[list[dict[str, str]]] = None,
    ) -> AgentReply:
        if not self._llm.has_api_key():
            return AgentReply(
                False,
                "Connect an AI API in Settings before using the editing agent.",
            )

        raw_doc = app.resume if mode == "resume" else app.cover_letter
        if raw_doc is None:
            label = "resume" if mode == "resume" else "cover letter"
            return AgentReply(False, f"Generate a {label} first before requesting edits.")

        doc_cls: type[Resume] | type[CoverLetter] = Resume if mode == "resume" else CoverLetter
        working_doc: Resume | CoverLetter = doc_cls.model_validate(raw_doc)
        baseline_json = json.dumps(working_doc.to_dict(), sort_keys=True, ensure_ascii=False)

        edit_ops = RESUME_OPS if mode == "resume" else LETTER_OPS
        read_map: dict[str, type[BaseModel]] = {cls.__name__: cls for cls in READ_OPS}
        edit_map: dict[str, type[BaseModel]] = {cls.__name__: cls for cls in edit_ops}
        tool_schemas: list[type[BaseModel]] = [*READ_OPS, *edit_ops]

        repo = self._get_memory()
        messages: list[Any] = [SystemMessage(content=self._system_prompt(app, mode))]
        if history:
            for entry in history[-8:]:
                role = entry.get("role", "user")
                text = str(entry.get("text", "")).strip()
                if not text:
                    continue
                messages.append(AIMessage(content=text) if role == "assistant" else HumanMessage(content=text))
        messages.append(
            HumanMessage(
                content=(
                    f"User request: {instruction}\n\n"
                    f"Current {mode.replace('_', ' ')} outline (call GetCurrentDocument for full text):\n"
                    f"{_summarize_doc_outline(mode, working_doc)}"
                )
            )
        )

        try:
            final_message = ""
            for _ in range(_MAX_TURNS):
                ai_msg = self._llm.tools(tool_schemas, messages, step="agent_edit")
                messages.append(ai_msg)

                tool_calls = getattr(ai_msg, "tool_calls", None) or []
                if not tool_calls:
                    final_message = _extract_text(getattr(ai_msg, "content", ""))
                    break

                for call in tool_calls:
                    name = str(call.get("name", ""))
                    args = call.get("args") or {}
                    call_id = str(call.get("id") or name)
                    result: str

                    if name in read_map:
                        try:
                            op = read_map[name].model_validate(args)
                            if isinstance(op, GetCurrentDocument):
                                result = op.run(working_doc)
                            elif isinstance(op, GetJobContext):
                                result = op.run(app)
                            else:
                                result = op.run(repo)  # type: ignore[attr-defined]
                        except ValidationError as exc:
                            result = f"Error: invalid arguments for {name}: {exc}"
                        except Exception as exc:
                            result = f"Error in {name}: {exc}"
                    elif name in edit_map:
                        try:
                            op = edit_map[name].model_validate(args)
                            working_doc = op.apply(working_doc, repo=repo)  # type: ignore[attr-defined]
                            result = "ok"
                        except ValidationError as exc:
                            result = f"Error: invalid arguments for {name}: {exc}"
                        except Exception as exc:
                            result = f"Error in {name}: {exc}"
                    else:
                        result = f"Error: unknown tool '{name}'."

                    messages.append(ToolMessage(content=result, tool_call_id=call_id))
            else:
                final_message = "Stopped after reaching the maximum number of tool steps."

            updated_dict = working_doc.to_dict()
            changed = json.dumps(updated_dict, sort_keys=True, ensure_ascii=False) != baseline_json
            if changed:
                return AgentReply(True, final_message or "Updated the document.", updated_dict)
            return AgentReply(False, final_message or "No changes were made.", None)
        except AIError as exc:
            logger.warning("Document agent failed: %s", exc)
            return AgentReply(False, f"AI editing failed: {exc}", None)
        except Exception as exc:
            logger.warning("Document agent failed unexpectedly: %s", exc)
            return AgentReply(False, f"AI editing failed: {exc}", None)

    @staticmethod
    def _system_prompt(app: ApplicationRecord, mode: DocumentMode) -> str:
        doc_label = "resume" if mode == "resume" else "cover letter"
        return (
            f"You are an editing agent helping tailor a {doc_label} for "
            f"{app.role or 'this role'} at {app.company or 'the company'}.\n"
            "Use your tools to ground every claim in the user's real experiences, profile, skills, and job description.\n"
            "- Search or read experiences BEFORE adding new facts, metrics, technologies, projects, or courses.\n"
            "- Never fabricate companies, roles, degrees, dates, links, or metrics.\n"
            "- Apply edits using the provided edit tools rather than pasting raw JSON in your reply.\n"
            "- After finishing, respond briefly in plain text summarizing what you changed (or why no change was made)."
        )
