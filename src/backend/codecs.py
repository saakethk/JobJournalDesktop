"""Serialization codecs and display formatting helpers for documents."""

from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime
import re
from typing import Any, Optional

from .types import (
    CoverLetter,
    EducationItem,
    ExpItem,
    Header,
    ProjectItem,
    Resume,
    Section,
    SkillItem,
)


def slugify(text: str, fallback: str = "item") -> str:
    return re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_") or fallback


def serialize_dt(val: Any) -> Any:
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    return val


def deserialize_dt(val: Any) -> Any:
    if isinstance(val, str):
        text = val.strip()
        if text.lower() == "present":
            return "Present"
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y-%m"):
            try:
                return datetime.strptime(text[:19], fmt)
            except ValueError:
                continue
    return val


def fmt_display_date(val: Any) -> str:
    """Formats a date string or date/datetime object as 'Mon YYYY'."""
    if val is None or val == "":
        return ""
    if isinstance(val, str):
        if val.strip().lower() == "present":
            return "Present"
        for fmt in ("%Y-%m-%dT%H:%M:%S", "%Y-%m-%d", "%Y-%m"):
            try:
                return datetime.strptime(val[:19], fmt).strftime("%b %Y")
            except ValueError:
                continue
        return val
    if isinstance(val, (datetime, date)):
        return val.strftime("%b %Y")
    return str(val)


def resume_to_dict(resume: Resume) -> dict[str, Any]:
    """Serializes a Resume dataclass tree into JSON-safe dictionaries."""
    sections_data = []
    for sec in resume.sections:
        if sec is None:
            continue
        items_data = []
        for item in sec.items:
            payload = asdict(item)
            payload["_kind"] = type(item).__name__
            if "start_date" in payload:
                payload["start_date"] = serialize_dt(payload["start_date"])
            if "end_date" in payload:
                payload["end_date"] = serialize_dt(payload["end_date"])
            items_data.append(payload)
        sections_data.append({"title": sec.title, "items": items_data})
    return {
        "header": {"name": resume.header.name, "links": dict(resume.header.links)},
        "sections": sections_data,
    }


def resume_from_dict(data: dict[str, Any]) -> Resume:
    """Reconstructs a Resume dataclass tree from serialized JSON dictionaries."""
    header = Header(
        name=data["header"]["name"],
        links=dict(data["header"].get("links", {})),
    )
    sections: list[Section] = []
    for sec in data.get("sections", []):
        items: list[Any] = []
        for raw in sec.get("items", []):
            kind = raw.get("_kind")
            payload = {k: v for k, v in raw.items() if k != "_kind"}
            if "start_date" in payload:
                payload["start_date"] = deserialize_dt(payload["start_date"])
            if "end_date" in payload:
                payload["end_date"] = deserialize_dt(payload["end_date"])
            if kind == "SkillItem":
                items.append(SkillItem(**payload))
            elif kind == "EducationItem":
                items.append(EducationItem(**payload))
            elif kind == "ExpItem":
                items.append(ExpItem(**payload))
            elif kind == "ProjectItem":
                items.append(ProjectItem(**payload))
        sections.append(Section(title=sec["title"], items=items))
    return Resume(header=header, sections=sections)


def cover_letter_to_dict(cl: CoverLetter) -> dict[str, Any]:
    paras = cl.paras.paras if hasattr(cl.paras, "paras") else list(cl.paras)
    return {
        "header": {"name": cl.header.name, "links": dict(cl.header.links)},
        "paras": [str(p) for p in paras if str(p).strip()],
    }


def cover_letter_from_dict(data: dict[str, Any]) -> CoverLetter:
    header = Header(
        name=data["header"]["name"],
        links=dict(data["header"].get("links", {})),
    )
    return CoverLetter(header=header, paras=list(data.get("paras", [])))


def extract_resume_exp_ids(resume_dict: Optional[dict[str, Any]]) -> list[str]:
    if not resume_dict:
        return []
    return [
        item["id"]
        for sec in resume_dict.get("sections", [])
        for item in sec.get("items", [])
        if item.get("_kind") != "SkillItem" and item.get("id")
    ]


def format_display_link(url: str) -> str:
    """Shortens a URL into a crisp single-line label (no scheme, www, or trailing slash)."""
    clean = str(url or "").strip()
    if clean.lower().startswith("mailto:"):
        return clean[7:].strip()
    clean = re.sub(r"^https?://", "", clean, flags=re.IGNORECASE)
    clean = re.sub(r"^www\.", "", clean, flags=re.IGNORECASE)
    return clean.rstrip("/")


def normalize_cover_letter_paras(paras: list[str], sender_name: str = "") -> list[str]:
    """Ensures salutation and sign-off are cleanly separated from body paragraphs."""
    out: list[str] = []
    for raw in paras:
        text = str(raw or "").strip()
        if not text:
            continue
        match = re.match(r"^(Dear\s+[^,\n]{1,60},)\s+(.+)$", text, flags=re.DOTALL)
        if match and not out:
            out.append(match.group(1).strip())
            out.append(match.group(2).strip())
        else:
            out.append(text)

    if sender_name.strip() and out:
        tail = out[-1].lower()
        has_signoff = any(
            kw in tail
            for kw in ("sincerely", "best regards", "warm regards", "regards,", "respectfully", "best,")
        )
        if not has_signoff:
            out.append(f"Sincerely,\n{sender_name.strip()}")
    return out
