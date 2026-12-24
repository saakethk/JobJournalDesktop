"""Single-step cover letter generation using LLMClient."""

from __future__ import annotations

from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from ..codecs import normalize_cover_letter_paras
from ..models import CoverLetter
from .client import LLMClient, load_prompt
from .schemas import CoverLetterOutput, ParsedJobDesc
from .sections import build_header


def generate_cover_letter_doc(
    llm: LLMClient,
    desc: ParsedJobDesc,
    raw_mem: Any,
    relevant_docs: list[Any],
) -> CoverLetter:
    """Drafts a tailored CoverLetter from the parsed JD and grounded experience docs."""
    header = build_header(raw_mem)
    job_reqs = "\n".join(desc.requirements)
    exps_str = "\n".join(
        f"{doc.metadata.model_dump()}: {doc.content}" for doc in relevant_docs
    )
    messages = [
        SystemMessage(content=load_prompt("cover_letter_gen")),
        HumanMessage(
            content=(
                f"Target Role: {desc.job_title or 'Not specified'}\n"
                f"Company: {desc.company or 'Not specified'}\n"
                f"Job Reqs:\n{job_reqs}\n\n"
                f"Experience Context:\n{exps_str}"
            )
        ),
    ]
    out = llm.structured(CoverLetterOutput, messages, step="gen_cover_letter")
    paras = normalize_cover_letter_paras(list(out.paras), header.name)
    return CoverLetter(header=header, paras=paras)
