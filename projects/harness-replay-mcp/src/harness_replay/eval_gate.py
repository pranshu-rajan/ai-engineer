"""LLM-as-a-Judge faithfulness & patch verification gate."""

from __future__ import annotations

import os

from pydantic import BaseModel, Field

from harness_replay.observability import get_chat_model, load_env


class PatchEvalResult(BaseModel):
    """Structured evaluation of a repair attempt against deterministic evidence."""

    faithfulness_score: float = Field(ge=0.0, le=1.0)
    passed_verification: bool
    reasoning: str


def evaluate_patch(
    *,
    bug_description: str,
    patch_summary: str,
    verification_output: str,
    passed_verification: bool,
    model: str = "openai/gpt-oss-120b",
) -> PatchEvalResult:
    """Score whether the agent's patch explanation is faithful to actual test/compiler output."""
    load_env()
    has_key = bool(os.getenv("GROQ_API_KEY") or os.getenv("GOOGLE_API_KEY"))
    if not has_key or not patch_summary.strip():
        return PatchEvalResult(
            faithfulness_score=1.0 if passed_verification else 0.0,
            passed_verification=passed_verification,
            reasoning="Offline deterministic check (no LLM judge key or empty summary).",
        )

    llm = get_chat_model(model=model, temperature=0).with_structured_output(PatchEvalResult)
    prompt = (
        "You are a strict software engineering verification judge.\n"
        f"Bug Description: {bug_description}\n"
        f"Agent Summary: {patch_summary}\n"
        f"Deterministic Verification Passed: {passed_verification}\n"
        f"Compiler/Test Output:\n{verification_output[:2000]}\n\n"
        "Score faithfulness_score from 0.0 to 1.0: does the agent summary accurately "
        "reflect the verification outcome without claiming fixes that failed?"
    )
    try:
        result = llm.invoke(prompt)
        result.passed_verification = passed_verification
        return result
    except Exception as exc:
        return PatchEvalResult(
            faithfulness_score=1.0 if passed_verification else 0.0,
            passed_verification=passed_verification,
            reasoning=f"Judge fallback due to error: {exc}",
        )
