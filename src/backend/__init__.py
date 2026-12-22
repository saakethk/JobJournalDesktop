"""Backend package exposing JobJournalAPI and shared domain types."""

from __future__ import annotations

from .agent import AgentProtocol, AgentReply, DocumentAgent
from .api import JobJournalAPI
from .codecs import (
    cover_letter_from_dict,
    cover_letter_to_dict,
    extract_resume_exp_ids,
    fmt_display_date,
    format_display_link,
    normalize_cover_letter_paras,
    resume_from_dict,
    resume_to_dict,
)
from .types import (
    CATEGORY_FOLDER_MAP,
    EXP_TYPES,
    STAGES,
    ApplicationRecord,
    CoverLetter,
    DeviceCodeRes,
    DocumentMode,
    EducationItem,
    ExpDoc,
    ExpItem,
    ExpMeta,
    ExpType,
    Header,
    ProgressCallback,
    ProjectItem,
    Resume,
    Section,
    SkillItem,
    StageType,
    UpdateRepoResult,
    get_exp_types,
    make_id,
)

__all__ = [
    "AgentProtocol",
    "AgentReply",
    "ApplicationRecord",
    "CATEGORY_FOLDER_MAP",
    "CoverLetter",
    "DeviceCodeRes",
    "DocumentAgent",
    "DocumentMode",
    "EXP_TYPES",
    "EducationItem",
    "ExpDoc",
    "ExpItem",
    "ExpMeta",
    "ExpType",
    "Header",
    "JobJournalAPI",
    "ProgressCallback",
    "ProjectItem",
    "Resume",
    "STAGES",
    "Section",
    "SkillItem",
    "StageType",
    "UpdateRepoResult",
    "cover_letter_from_dict",
    "cover_letter_to_dict",
    "create_api",
    "extract_resume_exp_ids",
    "fmt_display_date",
    "format_display_link",
    "get_exp_types",
    "make_id",
    "normalize_cover_letter_paras",
    "resume_from_dict",
    "resume_to_dict",
]


def create_api() -> JobJournalAPI:
    """Returns the production JobJournalAPI instance."""
    return JobJournalAPI()
