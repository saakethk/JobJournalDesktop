"""Targeted cover letter editing tools for the document agent."""

from __future__ import annotations

from typing import Any

from langchain_core.tools import BaseTool, tool


def build_cover_letter_tools(working_doc: dict[str, Any]) -> list[BaseTool]:
    """Mutates working_doc in place using validated cover letter paragraph operations."""

    @tool
    def update_paragraph(index: int, text: str) -> str:
        """Replace a paragraph (0-based index) in the cover letter."""
        paras = working_doc.setdefault("paras", [])
        if not (0 <= index < len(paras)):
            return f"Error: paragraph index {index} out of range (len={len(paras)})."
        paras[index] = text.strip()
        return f"Updated paragraph {index}."

    @tool
    def insert_paragraph(index: int, text: str) -> str:
        """Insert a new paragraph at the given 0-based index in the cover letter."""
        paras = working_doc.setdefault("paras", [])
        clean = text.strip()
        if not clean:
            return "Error: paragraph text cannot be empty."
        pos = max(0, min(index, len(paras)))
        paras.insert(pos, clean)
        return f"Inserted paragraph at index {pos}."

    @tool
    def remove_paragraph(index: int) -> str:
        """Remove the paragraph at the given 0-based index from the cover letter."""
        paras = working_doc.setdefault("paras", [])
        if not (0 <= index < len(paras)):
            return f"Error: paragraph index {index} out of range (len={len(paras)})."
        paras.pop(index)
        return f"Removed paragraph {index}."

    @tool
    def replace_cover_letter(paragraphs: list[str]) -> str:
        """Replace the full list of cover letter paragraphs."""
        clean = [p.strip() for p in paragraphs if str(p).strip()]
        if not clean:
            return "Error: paragraphs cannot be empty."
        working_doc["paras"] = clean
        return f"Replaced cover letter with {len(clean)} paragraphs."

    return [
        update_paragraph,
        insert_paragraph,
        remove_paragraph,
        replace_cover_letter,
    ]
