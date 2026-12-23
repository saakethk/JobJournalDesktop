"""Job Journal backend package."""

from .ai import LLMClient, LLMRanker, ModelConfig
from .ai.agent import AgentProtocol, AgentReply, DocumentAgent
from .api import JobJournalAPI
from .codecs import (
    extract_resume_exp_ids,
    fmt_display_date,
    format_display_link,
    normalize_cover_letter_paras,
    slugify,
)
from .errors import AIAuthError, AIConfigError, AIError, AIRateLimitError, BackendError, StorageError
from .models import (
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
from .storage import (
    DEFAULT_APPS_PATH,
    DEFAULT_AUTH_PATH,
    DEFAULT_EXPERIENCES_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_SETTINGS_PATH,
    ApplicationStore,
    MemoryStore,
    SettingsStore,
)

__all__ = [
    "AIAuthError",
    "AIConfigError",
    "AIError",
    "AIRateLimitError",
    "AgentProtocol",
    "AgentReply",
    "ApplicationRecord",
    "ApplicationStore",
    "BackendError",
    "CATEGORY_FOLDER_MAP",
    "CoverLetter",
    "DEFAULT_APPS_PATH",
    "DEFAULT_AUTH_PATH",
    "DEFAULT_EXPERIENCES_DIR",
    "DEFAULT_OUTPUT_DIR",
    "DEFAULT_SETTINGS_PATH",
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
    "LLMClient",
    "LLMRanker",
    "MemoryStore",
    "ModelConfig",
    "ProgressCallback",
    "ProjectItem",
    "Resume",
    "STAGES",
    "Section",
    "SettingsStore",
    "SkillItem",
    "StageType",
    "StorageError",
    "UpdateRepoResult",
    "create_api",
    "extract_resume_exp_ids",
    "fmt_display_date",
    "format_display_link",
    "get_exp_types",
    "make_id",
    "normalize_cover_letter_paras",
    "slugify",
]


def create_api(**kwargs) -> JobJournalAPI:
    """Convenience factory returning a configured JobJournalAPI instance."""
    return JobJournalAPI(**kwargs)
