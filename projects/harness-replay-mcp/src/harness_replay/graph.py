"""LangGraph stateful repair & replay loop with bounded retries and atomic rollback."""

from __future__ import annotations

import os
import uuid
from pathlib import Path
from typing import Annotated, TypedDict

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.tools import tool
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph
from langgraph.graph.message import add_messages

from harness_replay.eval_gate import evaluate_patch
from harness_replay.observability import (
    get_chat_model,
    get_langfuse_callback,
    load_env,
    record_langfuse_score,
)
from harness_replay.sandbox import WorkspaceSnapshot, make_workspace_tools, verify_workspace
from harness_replay.signature import SignatureStore, compute_signature

DEFAULT_MODEL = "openai/gpt-oss-120b"


class HarnessState(TypedDict):
    """State tracked across the cyclic LangGraph verification loop."""

    run_id: str
    workspace: str
    bug_description: str
    test_cmd: str
    attempts: int
    max_attempts: int
    passed: bool
    rolled_back: bool
    signature_id: str
    historical_matches: list[dict]
    verification_output: str
    patch_summary: str
    eval_score: float
    eval_reasoning: str
    messages: Annotated[list[BaseMessage], add_messages]


def _build_langchain_tools(workspace: Path) -> list:
    raw = make_workspace_tools(workspace)

    @tool
    def search_files(keyword: str = "") -> str:
        """Find source files in the workspace matching an optional keyword."""
        return raw["search_files"](keyword)

    @tool
    def search_in_file(path: str, keyword: str = "") -> str:
        """Inspect matching lines with line numbers in a workspace file."""
        return raw["search_in_file"](path, keyword)

    @tool
    def replace_line(path: str, line_number: int, new_line: str) -> str:
        """Replace a single line (1-indexed) in a workspace file."""
        return raw["replace_line"](path, line_number, new_line)

    tools = [search_files, search_in_file, replace_line]

    if os.getenv("TAVILY_API_KEY"):

        @tool
        def search_web_docs(query: str) -> str:
            """Search the web for compiler errors, library docs, or bug fixes."""
            try:
                from tavily import TavilyClient

                client = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))
                res = client.search(query=query, max_results=3)
                return "\n".join(
                    f"- {r.get('title', '')}: {r.get('content', '')[:300]}"
                    for r in res.get("results", [])
                )
            except Exception as exc:
                return f"Tavily search unavailable: {exc}"

        tools.append(search_web_docs)

    return tools


def run_harness_loop(
    *,
    workspace: str | Path,
    bug_description: str,
    test_cmd: str = "",
    max_attempts: int = 3,
    model: str = DEFAULT_MODEL,
    store: SignatureStore | None = None,
) -> dict:
    """Execute the LangGraph verify-patch-rollback loop and record results."""
    load_env()
    ws_path = Path(workspace).resolve()
    if not ws_path.is_dir():
        raise ValueError(f"Workspace does not exist: {ws_path}")

    sig_store = store or SignatureStore()
    snapshot = WorkspaceSnapshot(ws_path)
    run_id = uuid.uuid4().hex[:12]
    trace_id = uuid.uuid4().hex
    tools = _build_langchain_tools(ws_path)
    tool_map = {t.name: t for t in tools}

    def baseline_verify(state: HarnessState) -> dict:
        res = verify_workspace(ws_path, state["test_cmd"] or None)
        out = res.combined_output or f"exit={res.returncode}"
        sig = compute_signature(out)
        matches = sig_store.find_matching_fixes(out) if not res.passed else []
        hint = ""
        if matches:
            hint = "\nHistorical fixes with the SAME failure signature:\n" + "\n".join(
                f"- {m['patch_summary']}" for m in matches if m.get("patch_summary")
            )
        init_msg = HumanMessage(
            content=(
                f"Bug description: {state['bug_description']}\n"
                f"Baseline verification ({res.stage}) passed={res.passed}:\n{out[:2000]}{hint}"
            )
        )
        return {
            "passed": res.passed,
            "signature_id": sig,
            "historical_matches": matches,
            "verification_output": out,
            "messages": [init_msg],
        }

    def agent_patch(state: HarnessState) -> dict:
        if not (os.getenv("GROQ_API_KEY") or os.getenv("GOOGLE_API_KEY")):
            return {
                "attempts": state["attempts"] + 1,
                "patch_summary": "Skipped LLM patch: no GROQ_API_KEY or GEMINI_API_KEY configured.",
            }

        llm = get_chat_model(model=model, temperature=0).bind_tools(tools)
        sys_msg = SystemMessage(
            content=(
                "You are a surgical software repair agent. "
                "Inspect files with search_files and search_in_file, then fix the bug with "
                "minimal replace_line edits. When done editing, reply concisely explaining the fix."
            )
        )
        convo: list[BaseMessage] = [sys_msg, *state["messages"]]
        summary = ""
        for _ in range(8):
            ai_msg: AIMessage = llm.invoke(convo)
            convo.append(ai_msg)
            if not ai_msg.tool_calls:
                summary = str(ai_msg.content)
                break
            for tc in ai_msg.tool_calls:
                fn = tool_map.get(tc["name"])
                result = fn.invoke(tc["args"]) if fn else f"Unknown tool: {tc['name']}"
                convo.append(ToolMessage(content=str(result), tool_call_id=tc["id"]))

        return {
            "attempts": state["attempts"] + 1,
            "patch_summary": summary or "Applied candidate edit.",
            "messages": convo[len(state["messages"]) + 1 :],
        }

    def harness_verify(state: HarnessState) -> dict:
        res = verify_workspace(ws_path, state["test_cmd"] or None)
        out = res.combined_output or f"exit={res.returncode}"
        feedback = HumanMessage(
            content=f"Verification attempt {state['attempts']} passed={res.passed}:\n{out[:2000]}"
        )
        return {
            "passed": res.passed,
            "verification_output": out,
            "messages": [feedback],
        }

    def rollback_node(state: HarnessState) -> dict:
        snapshot.rollback()
        return {"rolled_back": True}

    def eval_gate(state: HarnessState) -> dict:
        ev = evaluate_patch(
            bug_description=state["bug_description"],
            patch_summary=state["patch_summary"],
            verification_output=state["verification_output"],
            passed_verification=state["passed"],
        )
        status = "passed" if state["passed"] else "rolled_back"
        sig_store.record_run(
            run_id=state["run_id"],
            workspace=state["workspace"],
            bug_description=state["bug_description"],
            error_text=state["verification_output"],
            status=status,
            attempts=state["attempts"],
            patch_summary=state["patch_summary"],
            eval_score=ev.faithfulness_score,
            trace_id=trace_id,
            state={
                "signature_id": state["signature_id"],
                "rolled_back": state["rolled_back"],
                "eval_reasoning": ev.reasoning,
            },
        )
        record_langfuse_score(trace_id, "patch_faithfulness", ev.faithfulness_score, ev.reasoning)
        return {"eval_score": ev.faithfulness_score, "eval_reasoning": ev.reasoning}

    def route_after_baseline(state: HarnessState) -> str:
        return "eval_gate" if state["passed"] else "agent_patch"

    def route_after_verify(state: HarnessState) -> str:
        if state["passed"]:
            return "eval_gate"
        if state["attempts"] >= state["max_attempts"] or not (
            os.getenv("GROQ_API_KEY") or os.getenv("GOOGLE_API_KEY")
        ):
            return "rollback_node"
        return "agent_patch"

    builder = StateGraph(HarnessState)
    builder.add_node("baseline_verify", baseline_verify)
    builder.add_node("agent_patch", agent_patch)
    builder.add_node("harness_verify", harness_verify)
    builder.add_node("rollback_node", rollback_node)
    builder.add_node("eval_gate", eval_gate)

    builder.set_entry_point("baseline_verify")
    builder.add_conditional_edges("baseline_verify", route_after_baseline)
    builder.add_edge("agent_patch", "harness_verify")
    builder.add_conditional_edges("harness_verify", route_after_verify)
    builder.add_edge("rollback_node", "eval_gate")
    builder.add_edge("eval_gate", END)

    graph = builder.compile(checkpointer=MemorySaver())
    cb = get_langfuse_callback(trace_id=trace_id, session_id=run_id)
    config: dict = {"configurable": {"thread_id": run_id}}
    if cb:
        config["callbacks"] = [cb]

    try:
        final_state = graph.invoke(
            {
                "run_id": run_id,
                "workspace": str(ws_path),
                "bug_description": bug_description,
                "test_cmd": test_cmd,
                "attempts": 0,
                "max_attempts": max_attempts,
                "passed": False,
                "rolled_back": False,
                "signature_id": "",
                "historical_matches": [],
                "verification_output": "",
                "patch_summary": "",
                "eval_score": 0.0,
                "eval_reasoning": "",
                "messages": [],
            },
            config=config,
        )
    finally:
        snapshot.cleanup()

    return {
        "run_id": final_state["run_id"],
        "trace_id": trace_id,
        "passed": final_state["passed"],
        "rolled_back": final_state["rolled_back"],
        "attempts": final_state["attempts"],
        "signature_id": final_state["signature_id"],
        "historical_matches": final_state["historical_matches"],
        "patch_summary": final_state["patch_summary"],
        "eval_score": final_state["eval_score"],
        "eval_reasoning": final_state["eval_reasoning"],
        "verification_output": final_state["verification_output"],
    }
