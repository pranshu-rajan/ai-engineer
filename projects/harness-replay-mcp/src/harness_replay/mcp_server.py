"""FastMCP server exposing deterministic verification, failure clustering, and LangGraph replay."""

from __future__ import annotations

from pathlib import Path

from mcp.server.mcpserver import MCPServer

from harness_replay.graph import run_harness_loop
from harness_replay.sandbox import verify_workspace
from harness_replay.signature import (
    SignatureStore,
    compute_signature,
    jaccard_similarity,
    winnow_kgrams,
)

mcp = MCPServer("harness-replay-mcp")


@mcp.tool()
def verify_workspace_tool(workspace: str, test_cmd: str = "") -> dict:
    """Run deterministic compiler/test verification and compute the failure signature."""
    res = verify_workspace(Path(workspace), test_cmd or None)
    output = res.combined_output
    return {
        "passed": res.passed,
        "stage": res.stage,
        "returncode": res.returncode,
        "signature_id": compute_signature(output) if not res.passed else "",
        "output": output[:3000],
    }


@mcp.tool()
def run_verified_patch_loop_tool(
    workspace: str,
    bug_description: str,
    test_cmd: str = "",
    max_attempts: int = 3,
) -> dict:
    """Run the bounded LangGraph repair loop with Langfuse tracing and atomic rollback."""
    return run_harness_loop(
        workspace=workspace,
        bug_description=bug_description,
        test_cmd=test_cmd,
        max_attempts=max_attempts,
    )


@mcp.tool()
def cluster_failures_tool() -> list[dict]:
    """Group recorded failures by deterministic signature ID (zero LLM cost)."""
    return SignatureStore().cluster_failures()


@mcp.tool()
def list_runs_tool(limit: int = 20) -> list[dict]:
    """List recent verification and repair runs."""
    return SignatureStore().list_runs(limit=limit)


@mcp.tool()
def replay_run_tool(run_id: str) -> dict:
    """Retrieve a saved run state by run_id and re-run deterministic verification."""
    store = SignatureStore()
    saved = store.get_run(run_id)
    if not saved:
        return {"error": f"Run '{run_id}' not found."}
    current = verify_workspace(Path(saved["workspace"]))
    return {
        "saved_run": saved,
        "current_verification": {
            "passed": current.passed,
            "stage": current.stage,
            "returncode": current.returncode,
            "output": current.combined_output[:2000],
        },
    }


@mcp.tool()
def compare_code_similarity_tool(snippet_a: str, snippet_b: str) -> dict:
    """Compute winnowed k-gram Jaccard similarity between two code snippets."""
    fp_a = winnow_kgrams(snippet_a)
    fp_b = winnow_kgrams(snippet_b)
    return {
        "similarity": round(jaccard_similarity(fp_a, fp_b), 4),
        "kgrams_a": len(fp_a),
        "kgrams_b": len(fp_b),
    }


def main() -> None:
    mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
