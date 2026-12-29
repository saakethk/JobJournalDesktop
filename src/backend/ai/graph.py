"""LangGraph resume generation DAG (wiring only)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional, TypedDict

from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from ..models import ProgressCallback, Resume, Section
from .client import LLMClient
from .ranker import LLMRanker
from .schemas import ParsedJobDesc
from .sections import (
    build_education,
    build_exp_section,
    build_header,
    build_projects,
    build_skills,
)


class ResumeGenerationConfig(BaseModel):
    """User-configurable default item and bullet counts for generated resumes."""

    experience_max_items: int = Field(default=4, ge=0, le=20)
    experience_max_bullets: int = Field(default=4, ge=1, le=15)
    extracurriculars_max_items: int = Field(default=4, ge=0, le=20)
    extracurriculars_max_bullets: int = Field(default=4, ge=1, le=15)
    projects_max_items: int = Field(default=4, ge=0, le=20)
    skills_max_per_category: int = Field(default=10, ge=0, le=50)
    education_max_courses: int = Field(default=10, ge=0, le=30)


@dataclass
class ResumeRuntime:
    """Dependencies injected into the resume graph at invocation time."""

    llm: LLMClient
    ranker: LLMRanker
    raw_mem: Any
    config: ResumeGenerationConfig = field(default_factory=ResumeGenerationConfig)


class ResumeState(TypedDict, total=False):
    desc: ParsedJobDesc
    education: Optional[Section]
    skills: Optional[Section]
    experience: Optional[Section]
    extracurriculars: Optional[Section]
    projects: Optional[Section]
    used_exp_ids: list[str]
    resume: Optional[Resume]


_PROGRESS_LABELS: dict[str, str] = {
    "build_education": "Selecting relevant education & courses...",
    "build_skills": "Ranking relevant skills...",
    "build_experience": "Drafting experience bullets...",
    "build_extracurriculars": "Drafting extracurricular bullets...",
    "build_projects": "Summarizing relevant projects...",
    "assemble": "Assembling tailored resume...",
}


def compile_resume_graph(runtime: ResumeRuntime) -> Any:
    """Builds the parallel section graph matching the current behavior."""

    cfg = runtime.config

    def _node_education(state: ResumeState) -> dict[str, Any]:
        return {
            "education": build_education(
                state["desc"],
                runtime.raw_mem,
                runtime.ranker,
                max_courses=cfg.education_max_courses,
            )
        }

    def _node_skills(state: ResumeState) -> dict[str, Any]:
        return {
            "skills": build_skills(
                state["desc"],
                runtime.raw_mem,
                runtime.ranker,
                max_skills=cfg.skills_max_per_category,
            )
        }

    def _node_experience(state: ResumeState) -> dict[str, Any]:
        sec = build_exp_section(
            "Experience",
            "work",
            state["desc"],
            runtime.raw_mem,
            runtime.llm,
            runtime.ranker,
            max_bullets=cfg.experience_max_bullets,
            max_items=cfg.experience_max_items,
        )
        used = [item.id for item in sec.items] if sec else []
        return {"experience": sec, "used_exp_ids": used}

    def _node_extracurriculars(state: ResumeState) -> dict[str, Any]:
        sec = build_exp_section(
            "Extracurriculars",
            "extracurricular",
            state["desc"],
            runtime.raw_mem,
            runtime.llm,
            runtime.ranker,
            max_bullets=cfg.extracurriculars_max_bullets,
            max_items=cfg.extracurriculars_max_items,
        )
        return {"extracurriculars": sec}

    def _node_projects(state: ResumeState) -> dict[str, Any]:
        excluded = set(state.get("used_exp_ids") or [])
        sec = build_projects(
            state["desc"],
            runtime.raw_mem,
            runtime.llm,
            runtime.ranker,
            excluded_ids=excluded,
            max_items=cfg.projects_max_items,
        )
        return {"projects": sec}

    def _node_assemble(state: ResumeState) -> dict[str, Any]:
        header = build_header(runtime.raw_mem)
        ordered = (
            state.get("education"),
            state.get("skills"),
            state.get("experience"),
            state.get("projects"),
            state.get("extracurriculars"),
        )
        sections = [sec for sec in ordered if sec is not None and sec.items]
        return {"resume": Resume(header=header, sections=sections)}

    builder = StateGraph(ResumeState)
    builder.add_node("build_education", _node_education)
    builder.add_node("build_skills", _node_skills)
    builder.add_node("build_extracurriculars", _node_extracurriculars)
    builder.add_node("build_experience", _node_experience)
    builder.add_node("build_projects", _node_projects)
    builder.add_node("assemble", _node_assemble)

    builder.add_edge(START, "build_education")
    builder.add_edge(START, "build_skills")
    builder.add_edge(START, "build_extracurriculars")
    builder.add_edge(START, "build_experience")
    builder.add_edge("build_experience", "build_projects")
    builder.add_edge(
        ["build_education", "build_skills", "build_extracurriculars", "build_projects"],
        "assemble",
    )
    builder.add_edge("assemble", END)

    return builder.compile()


def run_resume_graph(
    llm: LLMClient,
    ranker: LLMRanker,
    raw_mem: Any,
    desc: ParsedJobDesc,
    *,
    generation_config: Optional[ResumeGenerationConfig] = None,
    on_progress: ProgressCallback = None,
    max_concurrency: int = 2,
    recursion_limit: int = 10,
) -> Resume:
    """Runs the compiled resume DAG with bounded concurrency and progress streaming."""
    cfg = generation_config or ResumeGenerationConfig()
    graph = compile_resume_graph(ResumeRuntime(llm=llm, ranker=ranker, raw_mem=raw_mem, config=cfg))
    final_resume: Optional[Resume] = None
    config = {"max_concurrency": max_concurrency, "recursion_limit": recursion_limit}

    for update in graph.stream({"desc": desc}, config=config, stream_mode="updates"):
        for node_name, payload in update.items():
            if on_progress is not None and node_name in _PROGRESS_LABELS:
                on_progress(_PROGRESS_LABELS[node_name])
            if isinstance(payload, dict) and payload.get("resume") is not None:
                final_resume = payload["resume"]

    if final_resume is None:
        raise RuntimeError("Resume graph completed without producing a resume.")
    return final_resume
