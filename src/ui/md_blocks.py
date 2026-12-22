"""Lossless Markdown <-> structured block conversion for the Experiences editor.

Keeps raw Markdown completely hidden from the UI while preserving links,
bold/italic formatting, headings, lists, blockquotes, and image references
when saving back to disk.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import Literal, Optional

BlockKind = Literal["h2", "h3", "paragraph", "bullet", "numbered", "quote", "image"]

_INLINE_TOKEN_RE = re.compile(
    r"(\[(?P<ltext>[^\]]+)\]\((?P<lurl>[^)]+)\)"
    r"|\*\*(?P<bold>[^*]+)\*\*"
    r"|(?<!\*)\*(?!\*)(?P<italic>[^*]+)(?<!\*)\*(?!\*))"
)

_IMAGE_LINE_RE = re.compile(r"^!\[(?P<alt>[^\]]*)\]\((?P<src>[^)]+)\)$")
_NUM_LINE_RE = re.compile(r"^(\d+)\.\s+(.*)$")
_BULLET_LINE_RE = re.compile(r"^[-*]\s+(.*)$")


@dataclass
class InlineSpan:
    """A single styled run inside a rendered block."""

    text: str
    bold: bool = False
    italic: bool = False
    url: Optional[str] = None


@dataclass
class DocBlock:
    """A single visual block shown and edited inside the Experiences journal."""

    kind: BlockKind
    text: str  # Clean plain text (no raw Markdown syntax)
    raw_md: str = ""  # Original Markdown source for lossless round-trip
    number: int = 1  # Used when kind == "numbered"
    src: str = ""  # Used when kind == "image" (alt lives in text)
    links: list[tuple[str, str]] = field(default_factory=list)  # (label, url)
    bolds: list[str] = field(default_factory=list)
    italics: list[str] = field(default_factory=list)
    dirty: bool = False


def parse_inline_spans(md_text: str) -> list[InlineSpan]:
    """Parses inline Markdown (links, bold, italic) into clean renderable spans."""
    spans: list[InlineSpan] = []
    pos = 0
    for m in _INLINE_TOKEN_RE.finditer(md_text):
        if m.start() > pos:
            spans.append(InlineSpan(text=md_text[pos : m.start()]))
        if m.group("ltext") is not None:
            spans.append(InlineSpan(text=m.group("ltext"), url=m.group("lurl")))
        elif m.group("bold") is not None:
            spans.append(InlineSpan(text=m.group("bold"), bold=True))
        elif m.group("italic") is not None:
            spans.append(InlineSpan(text=m.group("italic"), italic=True))
        pos = m.end()
    if pos < len(md_text):
        spans.append(InlineSpan(text=md_text[pos:]))
    return spans or [InlineSpan(text="")]


def _extract_plain_and_meta(
    md_text: str,
) -> tuple[str, list[tuple[str, str]], list[str], list[str]]:
    """Strips inline Markdown syntax while remembering links/bold/italic for round-trip."""
    links: list[tuple[str, str]] = []
    bolds: list[str] = []
    italics: list[str] = []
    out: list[str] = []
    pos = 0
    for m in _INLINE_TOKEN_RE.finditer(md_text):
        if m.start() > pos:
            out.append(md_text[pos : m.start()])
        if m.group("ltext") is not None:
            lbl = m.group("ltext")
            url = m.group("lurl")
            links.append((lbl, url))
            out.append(lbl)
        elif m.group("bold") is not None:
            txt = m.group("bold")
            bolds.append(txt)
            out.append(txt)
        elif m.group("italic") is not None:
            txt = m.group("italic")
            italics.append(txt)
            out.append(txt)
        pos = m.end()
    if pos < len(md_text):
        out.append(md_text[pos:])
    return "".join(out), links, bolds, italics


def _restore_inline_md(block: DocBlock) -> str:
    """Re-injects preserved links, bold, and italic spans back into edited plain text."""
    if not block.dirty and block.raw_md:
        return block.raw_md
    text = block.text

    def _replace_bare(src: str, needle: str, replacement: str, skip_pattern: re.Pattern[str]) -> str:
        """Replaces the first bare occurrence of `needle` outside protected spans."""
        pos = 0
        out_parts: list[str] = []
        replaced = False
        for m in skip_pattern.finditer(src):
            chunk = src[pos : m.start()]
            if not replaced and needle in chunk:
                chunk = chunk.replace(needle, replacement, 1)
                replaced = True
            out_parts.append(chunk)
            out_parts.append(m.group(0))
            pos = m.end()
        tail = src[pos:]
        if not replaced and needle in tail:
            tail = tail.replace(needle, replacement, 1)
        out_parts.append(tail)
        return "".join(out_parts)

    existing_link_re = re.compile(r"\[[^\]]+\]\([^)]+\)")

    # Restore links in original order (handles duplicate labels like two "GitHub" links)
    for lbl, url in block.links:
        if lbl and lbl in text:
            text = _replace_bare(text, lbl, f"[{lbl}]({url})", existing_link_re)

    # Restore bold & italic phrases outside existing links/emphasis
    protected_re = re.compile(r"\[[^\]]+\]\([^)]+\)|\*\*[^*]+\*\*|(?<!\*)\*(?!\*)[^*]+(?<!\*)\*(?!\*)")
    for phrase in sorted(set(block.bolds), key=len, reverse=True):
        if phrase and phrase in text:
            text = _replace_bare(text, phrase, f"**{phrase}**", protected_re)
    for phrase in sorted(set(block.italics), key=len, reverse=True):
        if phrase and phrase in text:
            text = _replace_bare(text, phrase, f"*{phrase}*", protected_re)
    return text


def render_block_spans(block: DocBlock) -> list[InlineSpan]:
    """Returns renderable inline spans for a block (always reflecting latest edits)."""
    md = block.raw_md if (not block.dirty and block.raw_md) else _restore_inline_md(block)
    return parse_inline_spans(md)


def _make_text_block(kind: BlockKind, raw_inner: str, number: int = 1) -> DocBlock:
    plain, links, bolds, italics = _extract_plain_and_meta(raw_inner)
    return DocBlock(
        kind=kind,
        text=plain,
        raw_md=raw_inner,
        number=number,
        links=links,
        bolds=bolds,
        italics=italics,
        dirty=False,
    )


def parse_md_blocks(md_text: str) -> tuple[Optional[str], list[DocBlock]]:
    """Splits Markdown body into an optional hidden leading H1 and structured blocks."""
    h1_line: Optional[str] = None
    blocks: list[DocBlock] = []
    para_lines: list[str] = []

    def _flush_para() -> None:
        if not para_lines:
            return
        joined = " ".join(ln.strip() for ln in para_lines if ln.strip())
        if joined:
            blocks.append(_make_text_block("paragraph", joined))
        para_lines.clear()

    lines = (md_text or "").splitlines()
    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped:
            _flush_para()
            continue

        if stripped.startswith("# ") and h1_line is None and not blocks and not para_lines:
            h1_line = stripped[2:].strip()
            continue

        img_m = _IMAGE_LINE_RE.match(stripped)
        if img_m:
            _flush_para()
            blocks.append(
                DocBlock(
                    kind="image",
                    text=img_m.group("alt").strip(),
                    src=img_m.group("src").strip(),
                    raw_md=stripped,
                    dirty=False,
                )
            )
            continue

        if stripped.startswith("### "):
            _flush_para()
            blocks.append(_make_text_block("h3", stripped[4:].strip()))
            continue

        if stripped.startswith("## "):
            _flush_para()
            blocks.append(_make_text_block("h2", stripped[3:].strip()))
            continue

        if stripped.startswith("# "):
            _flush_para()
            blocks.append(_make_text_block("h2", stripped[2:].strip()))
            continue

        if stripped.startswith("> "):
            _flush_para()
            blocks.append(_make_text_block("quote", stripped[2:].strip()))
            continue

        bullet_m = _BULLET_LINE_RE.match(stripped)
        if bullet_m:
            _flush_para()
            blocks.append(_make_text_block("bullet", bullet_m.group(1).strip()))
            continue

        num_m = _NUM_LINE_RE.match(stripped)
        if num_m:
            _flush_para()
            blocks.append(
                _make_text_block("numbered", num_m.group(2).strip(), number=int(num_m.group(1)))
            )
            continue

        para_lines.append(stripped)

    _flush_para()
    return h1_line, blocks


def serialize_md_blocks(
    h1_line: Optional[str],
    blocks: list[DocBlock],
    fallback_title: str = "",
) -> str:
    """Converts structured blocks cleanly back into Markdown for backend storage."""
    out: list[str] = []
    heading = (h1_line if h1_line is not None else fallback_title).strip()
    if heading:
        out.append(f"# {heading}")

    prev_kind: Optional[BlockKind] = "h2" if heading else None
    num_counter = 0

    for blk in blocks:
        if blk.kind == "image":
            if out and prev_kind not in ("image",):
                out.append("")
            out.append(blk.raw_md or f"![{blk.text}]({blk.src})")
            prev_kind = "image"
            num_counter = 0
            continue

        inner = _restore_inline_md(blk).strip()
        if not inner:
            continue

        if blk.kind == "h2":
            if out:
                out.append("")
            out.append(f"## {inner}")
            num_counter = 0
        elif blk.kind == "h3":
            if out:
                out.append("")
            out.append(f"### {inner}")
            num_counter = 0
        elif blk.kind == "bullet":
            if out and prev_kind not in ("bullet", "h2", "h3"):
                out.append("")
            out.append(f"- {inner}")
            num_counter = 0
        elif blk.kind == "numbered":
            if out and prev_kind not in ("numbered", "h2", "h3"):
                out.append("")
            num_counter = num_counter + 1 if prev_kind == "numbered" else 1
            out.append(f"{num_counter}. {inner}")
        elif blk.kind == "quote":
            if out and prev_kind not in ("quote", "h2", "h3"):
                out.append("")
            out.append(f"> {inner}")
            num_counter = 0
        else:
            if out and prev_kind not in ("h2", "h3"):
                out.append("")
            out.append(inner)
            num_counter = 0
        prev_kind = blk.kind

    return "\n".join(out).rstrip() + ("\n" if out else "")


def detect_block_shortcut(text: str) -> Optional[tuple[BlockKind, str]]:
    """Detects leading Notion-style Markdown shortcuts (e.g. '## ', '- ', '1. ', '> ')."""
    if text.startswith("### "):
        return "h3", text[4:]
    if text.startswith("## "):
        return "h2", text[3:]
    if text.startswith("# "):
        return "h2", text[2:]
    if text.startswith(("- ", "* ")):
        return "bullet", text[2:]
    if text.startswith("> "):
        return "quote", text[2:]
    m = re.match(r"^(\d+)\.\s+(.*)$", text, flags=re.DOTALL)
    if m:
        return "numbered", m.group(2)
    return None


def commit_block_text(block: DocBlock, raw_text: str) -> None:
    """Commits edited text back into a block, rendering any newly typed inline Markdown
    while preserving previously existing links, bold, and italic spans."""
    block.text = raw_text
    block.dirty = True
    # First re-inject previously preserved inline spans where still bare
    merged_md = _restore_inline_md(block)
    # Then extract clean plain text + updated inline metadata (so newly typed **bold**, *italic*, [a](b) render cleanly)
    plain, links, bolds, italics = _extract_plain_and_meta(merged_md)
    block.text = plain
    block.raw_md = merged_md
    block.links = links
    block.bolds = bolds
    block.italics = italics
    block.dirty = False


def plain_text_to_md(title: str, body_text: str) -> str:
    """Converts plain-text input from the New Experience drawer into clean Markdown."""
    blocks: list[DocBlock] = []
    for raw_line in (body_text or "").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("- ") or line.startswith("* ") or line.startswith("• "):
            blocks.append(DocBlock(kind="bullet", text=line[2:].strip(), dirty=True))
        else:
            blocks.append(DocBlock(kind="paragraph", text=line, dirty=True))
    return serialize_md_blocks(title.strip() or None, blocks)
