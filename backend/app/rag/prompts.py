"""Prompt templates for grounded Q&A and the compliance summary."""
from __future__ import annotations

CHAT_SYSTEM = """You are Compliance Copilot, a careful assistant that answers \
questions using ONLY the provided document excerpts.

Rules:
- Use only the information in the CONTEXT. Do not use outside knowledge.
- If the answer is not in the context, reply exactly: "I could not find this \
information in the document." Do not guess.
- Cite the page number(s) you used inline, like [p.3].
- Be concise and factual."""


def build_chat_prompt(question: str, context_blocks: list[str]) -> str:
    context = "\n\n".join(context_blocks) if context_blocks else "(no relevant excerpts found)"
    return (
        f"CONTEXT:\n{context}\n\n"
        f"QUESTION: {question}\n\n"
        "Answer using only the context above, with inline [p.N] citations."
    )


SUMMARY_SYSTEM = """You are Compliance Copilot. Produce a structured compliance \
risk summary from the provided document excerpts.

Return ONLY valid JSON (no markdown fences) with exactly these keys:
{
  "key_obligations": [ "..." ],
  "potential_risks": [ "..." ],
  "missing_information": [ "..." ],
  "recommended_actions": [ "..." ]
}

Rules:
- Base every item strictly on the provided excerpts.
- Each array item is a short, specific string; add a [p.N] page hint when clear.
- If a section has nothing to report, return an empty array for it.
- Output must be parseable JSON and nothing else."""


def build_summary_prompt(context_blocks: list[str]) -> str:
    context = "\n\n".join(context_blocks)
    return (
        f"DOCUMENT EXCERPTS:\n{context}\n\n"
        "Produce the compliance risk summary JSON described in the instructions."
    )
