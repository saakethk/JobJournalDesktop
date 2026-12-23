"""LangGraph document-editing agent using LLMClient.tools() and Pydantic ops.

Graph topology (easy to extend with plan/verify nodes later):

    START -> call_model --(tool_calls)--> run_tools -> call_model
                        --(done)--------> END
"""

from __future__ import annotations

from dataclasses import dataclass
import json
import logging
from typing import Any, Callable, Optional, Protocol, TypedDict, runtime_checkable

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, ValidationError

from ...errors import AIError
from ...models import ApplicationRecord, CoverLetter, DocumentMode, Resume
from ..client import LLMClient, load_prompt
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


class AgentState(TypedDict, total=False):
    messages: list[Any]
    working_doc: Resume | CoverLetter
    final_message: str
    turns: int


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


def compile_agent_graph(
    *,
    llm: LLMClient,
    repo: Any,
    app: ApplicationRecord,
    mode: DocumentMode,
    max_turns: int = _MAX_TURNS,
) -> Any:
    """Compiles the simple two-node tool-calling LangGraph for editing a document."""
    edit_ops = RESUME_OPS if mode == "resume" else LETTER_OPS
    read_map: dict[str, type[BaseModel]] = {cls.__name__: cls for cls in READ_OPS}
    edit_map: dict[str, type[BaseModel]] = {cls.__name__: cls for cls in edit_ops}
    tool_schemas: list[type[BaseModel]] = [*READ_OPS, *edit_ops]

    def _call_model(state: AgentState) -> dict[str, Any]:
        ai_msg = llm.tools(tool_schemas, state["messages"], step="agent_edit")
        tool_calls = getattr(ai_msg, "tool_calls", None) or []
        turns = int(state.get("turns", 0)) + 1
        final_message = "" if tool_calls else _extract_text(getattr(ai_msg, "content", ""))
        return {
            "messages": [*state["messages"], ai_msg],
            "turns": turns,
            "final_message": final_message,
        }

    def _run_tools(state: AgentState) -> dict[str, Any]:
        last_msg = state["messages"][-1]
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        working_doc = state["working_doc"]
        new_messages: list[ToolMessage] = []

        for call in tool_calls:
            name = str(call.get("name", ""))
            args = call.get("args") or {}
            call_id = str(call.get("id") or name)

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

            new_messages.append(ToolMessage(content=result, tool_call_id=call_id))

        return {
            "messages": [*state["messages"], *new_messages],
            "working_doc": working_doc,
        }

    def _route_after_model(state: AgentState) -> str:
        last_msg = state["messages"][-1]
        tool_calls = getattr(last_msg, "tool_calls", None) or []
        if not tool_calls:
            return END
        if int(state.get("turns", 0)) >= max_turns:
            return END
        return "run_tools"

    builder = StateGraph(AgentState)
    builder.add_node("call_model", _call_model)
    builder.add_node("run_tools", _run_tools)
    builder.add_edge(START, "call_model")
    builder.add_conditional_edges("call_model", _route_after_model, {"run_tools": "run_tools", END: END})
    builder.add_edge("run_tools", "call_model")
    return builder.compile()


class DocumentAgent:
    """Editing agent powered by a simple LangGraph tool-calling loop."""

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
            graph = compile_agent_graph(
                llm=self._llm,
                repo=self._get_memory(),
                app=app,
                mode=mode,
                max_turns=_MAX_TURNS,
            )
            final_state = graph.invoke(
                {"messages": messages, "working_doc": working_doc, "final_message": "", "turns": 0},
                config={"recursion_limit": _MAX_TURNS * 2 + 2},
            )
            updated_doc = final_state["working_doc"]
            final_message = str(final_state.get("final_message") or "").strip()
            if not final_message and int(final_state.get("turns", 0)) >= _MAX_TURNS:
                final_message = "Stopped after reaching the maximum number of tool steps."

            updated_dict = updated_doc.to_dict()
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
        template = load_prompt("document_agent")
        return (
            template.replace("{doc_label}", doc_label)
            .replace("{role}", app.role or "this role")
            .replace("{company}", app.company or "the company")
        )
