"""Langfuse observability helpers with graceful local fallback."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv


def load_env() -> None:
    """Load .env exclusively from this project's root directory."""
    project_env = Path(__file__).resolve().parents[2] / ".env"
    if project_env.exists():
        load_dotenv(project_env, override=True)
    if os.getenv("GEMINI_API_KEY") and not os.getenv("GOOGLE_API_KEY"):
        os.environ["GOOGLE_API_KEY"] = os.environ["GEMINI_API_KEY"]
    if os.getenv("LANGFUSE_BASE_URL") and not os.getenv("LANGFUSE_HOST"):
        os.environ["LANGFUSE_HOST"] = os.environ["LANGFUSE_BASE_URL"]


def get_chat_model(model: str | None = None, temperature: float = 0) -> Any:
    """Return a LangChain chat model for Groq or Gemini based on model name / available keys."""
    load_env()
    chosen = model or (
        "openai/gpt-oss-120b" if os.getenv("GROQ_API_KEY") else "gemini-3-flash-preview"
    )
    if chosen.startswith("gemini-"):
        from langchain_google_genai import ChatGoogleGenerativeAI

        return ChatGoogleGenerativeAI(model=chosen)
    from langchain_groq import ChatGroq

    return ChatGroq(model=chosen, temperature=temperature)


def langfuse_enabled() -> bool:
    """Return True when Langfuse credentials are configured."""
    load_env()
    return bool(os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY"))


def get_langfuse_callback(trace_id: str | None = None, session_id: str | None = None) -> Any | None:
    """Create a Langfuse LangChain CallbackHandler if credentials exist."""
    if not langfuse_enabled():
        return None
    try:
        from langfuse.langchain import CallbackHandler

        return CallbackHandler()
    except Exception:
        return None


def record_langfuse_score(
    trace_id: str | None,
    name: str,
    value: float,
    comment: str = "",
) -> bool:
    """Push a numeric evaluation score to Langfuse if configured."""
    if not trace_id or not langfuse_enabled():
        return False
    try:
        from langfuse import Langfuse

        client = Langfuse()
        client.score(trace_id=trace_id, name=name, value=value, comment=comment)
        client.flush()
        return True
    except Exception:
        return False
