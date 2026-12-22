"""Agent protocol, reply model, and tool-calling execution loop."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
import json
import logging
from typing import Any, Callable, Optional, Protocol, runtime_checkable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import BaseTool

from ..codecs import cover_letter_from_dict, resume_from_dict
from ..llm.client import LLMClient
from ..storage.memory import MemoryStore
from ..types import ApplicationRecord, DocumentMode
from .tools import build_cover_letter_tools, build_library_tools, build_resume_tools

logger = logging.getLogger(__name__)

_MAX_TOOL_ITERATIONS = 8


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


def _summarize_doc_outline(mode: DocumentMode, doc: dict[str, Any]) -> str:
    """Compact structural outline sent on turn 1 instead of duplicating the full JSON."""
    if mode == "resume":
        lines = [f"Header: {doc.get('header', {}).get('name', '')}"]
        for sec in doc.get("sections", []):
            items = sec.get("items", [])
            summary = ", ".join(
                f"{item.get('id') or item.get('title')} ({len(item.get('bullets', []))} bullets)"
                if item.get("_kind") == "ExpItem"
                else str(item.get("id") or item.get("title"))
                for item in items
            )
            lines.append(f"- {sec.get('title')}: {summary or '(empty)'}")
        return "\n".join(lines)

    paras = doc.get("paras", [])
    lines = [f"Header: {doc.get('header', {}).get('name', '')}", f"Paragraphs ({len(paras)}):"]
    for idx, para in enumerate(paras):
        preview = " ".join(str(para).split())[:90]
        lines.append(f"  [{idx}] {preview}")
    return "\n".join(lines)


class DocumentAgent:
    """Agent that searches the user's experiences and edits documents via tool calls."""

    def __init__(self, llm: LLMClient, get_memory: Callable[[], MemoryStore]):
        self._llm = llm
        self._get_memory = get_memory

    def reset(self) -> None:
        return None

    def build_tools(
        self,
        app: ApplicationRecord,
        mode: DocumentMode,
        working_doc: dict[str, Any],
    ) -> list[BaseTool]:
        mem = self._get_memory()
        tools = build_library_tools(mem, app, working_doc)
        if mode == "resume":
            tools.extend(build_resume_tools(mem, working_doc))
        else:
            tools.extend(build_cover_letter_tools(working_doc))
        return tools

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

        doc = app.resume if mode == "resume" else app.cover_letter
        if doc is None:
            label = "resume" if mode == "resume" else "cover letter"
            return AgentReply(False, f"Generate a {label} first before requesting edits.")

        working_doc = deepcopy(doc)
        baseline_json = json.dumps(working_doc, sort_keys=True, ensure_ascii=False)
        tools = self.build_tools(app, mode, working_doc)
        tool_map: dict[str, BaseTool] = {t.name: t for t in tools}

        try:
            llm_with_tools = self._llm.get_chat_model().bind_tools(tools)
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
                        f"Current {mode.replace('_', ' ')} outline (call get_current_document for full text):\n"
                        f"{_summarize_doc_outline(mode, working_doc)}"
                    )
                )
            )

            final_message = ""
            for _ in range(_MAX_TOOL_ITERATIONS):
                ai_msg = llm_with_tools.invoke(messages)
                messages.append(ai_msg)

                tool_calls = getattr(ai_msg, "tool_calls", None) or []
                if not tool_calls:
                    final_message = _extract_text(getattr(ai_msg, "content", ""))
                    break

                for call in tool_calls:
                    name = call.get("name", "")
                    args = call.get("args") or {}
                    call_id = call.get("id") or name
                    selected = tool_map.get(name)
                    if selected is None:
                        result = f"Error: unknown tool '{name}'."
                    else:
                        try:
                            result = str(selected.invoke(args))
                        except Exception as exc:
                            result = f"Tool error in {name}: {exc}"
                    messages.append(ToolMessage(content=result, tool_call_id=call_id))
            else:
                final_message = "Stopped after reaching the maximum number of tool steps."

            changed = json.dumps(working_doc, sort_keys=True, ensure_ascii=False) != baseline_json
            if changed:
                if mode == "resume":
                    resume_from_dict(working_doc)
                else:
                    cover_letter_from_dict(working_doc)
                return AgentReply(True, final_message or "Updated the document.", working_doc)
            return AgentReply(False, final_message or "No changes were made.", None)
        except Exception as exc:
            logger.warning("Document agent failed: %s", exc)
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
