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
    """Serializes a Resume model into JSON-safe dictionaries."""
    return resume.to_dict()


def resume_from_dict(data: dict[str, Any]) -> Resume:
    """Reconstructs a Resume model from serialized JSON dictionaries."""
    return Resume.from_dict(data)


def cover_letter_to_dict(cl: CoverLetter) -> dict[str, Any]:
    return cl.to_dict()


def cover_letter_from_dict(data: dict[str, Any]) -> CoverLetter:
    return CoverLetter.from_dict(data)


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
