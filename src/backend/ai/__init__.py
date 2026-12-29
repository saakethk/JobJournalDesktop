"""AI layer: single LLMClient, ranking, section builders, cover letter, and LangGraph DAG."""

from .client import (
    LLMClient,
    ModelConfig,
    list_prompts,
    load_prompt,
    reset_prompt,
    save_prompt,
    set_prompts_override_dir,
)
from .cover_letter import generate_cover_letter_doc
from .graph import ResumeGenerationConfig, ResumeRuntime, compile_resume_graph, run_resume_graph
from .ranker import LLMRanker
from .schemas import Bullet, BulletsOutput, CoverLetterOutput, ParsedJobDesc, RankingOutput, SummaryOutput
from .sections import clean_jd_for_llm, extract_deadline, parse_job_description

__all__ = [
    "Bullet",
    "BulletsOutput",
    "CoverLetterOutput",
    "LLMClient",
    "LLMRanker",
    "ModelConfig",
    "ParsedJobDesc",
    "RankingOutput",
    "ResumeGenerationConfig",
    "ResumeRuntime",
    "SummaryOutput",
    "clean_jd_for_llm",
    "compile_resume_graph",
    "extract_deadline",
    "generate_cover_letter_doc",
    "list_prompts",
    "load_prompt",
    "parse_job_description",
    "reset_prompt",
    "run_resume_graph",
    "save_prompt",
    "set_prompts_override_dir",
]
