"""FastAPI HTTP server exposing the deterministic harness, LangGraph repair loop, and replay store."""

from __future__ import annotations

import os
from pathlib import Path

import uvicorn
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from harness_replay.graph import DEFAULT_MODEL, run_harness_loop
from harness_replay.observability import langfuse_enabled, load_env
from harness_replay.sandbox import verify_workspace
from harness_replay.signature import (
    SignatureStore,
    compute_signature,
    jaccard_similarity,
    winnow_kgrams,
)

load_env()

app = FastAPI(
    title="Harness Replay API",
    version="0.1.0",
    description="Deterministic verification harness, failure-signature clustering, and LangGraph replay API",
)

_origins = [
    o.strip()
    for o in os.getenv("ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if o.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def require_api_key(x_api_key: str | None = Header(default=None)) -> None:
    """Enforce X-API-Key authentication when HARNESS_API_KEY is configured."""
    expected = os.getenv("HARNESS_API_KEY", "").strip()
    if expected and x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing X-API-Key")


class VerifyRequest(BaseModel):
    workspace: str = "sample_workspace"
    test_cmd: str = ""


class FixRequest(BaseModel):
    workspace: str = "sample_workspace"
    bug_description: str
    test_cmd: str = ""
    max_attempts: int = Field(default=3, ge=1, le=5)
    model: str = DEFAULT_MODEL


class SimilarityRequest(BaseModel):
    snippet_a: str
    snippet_b: str


def _resolve_workspace(workspace: str) -> Path:
    p = Path(workspace)
    if not p.is_absolute():
        project_root = Path(__file__).resolve().parents[2]
        candidate = (project_root / p).resolve()
        if candidate.exists():
            p = candidate
    if not p.is_dir():
        raise HTTPException(status_code=400, detail=f"Workspace directory not found: {workspace}")
    return p


@app.get("/health")
def health() -> dict:
    """Healthcheck endpoint for load balancers and container orchestrators."""
    load_env()
    return {
        "status": "ok",
        "default_model": DEFAULT_MODEL,
        "langfuse_enabled": langfuse_enabled(),
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
        "gemini_configured": bool(os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")),
    }


@app.post("/api/verify", dependencies=[Depends(require_api_key)])
def api_verify(req: VerifyRequest) -> dict:
    ws = _resolve_workspace(req.workspace)
    res = verify_workspace(ws, req.test_cmd or None)
    output = res.combined_output
    return {
        "passed": res.passed,
        "stage": res.stage,
        "returncode": res.returncode,
        "signature_id": compute_signature(output) if not res.passed else "",
        "output": output[:4000],
    }


@app.post("/api/fix", dependencies=[Depends(require_api_key)])
def api_fix(req: FixRequest) -> dict:
    ws = _resolve_workspace(req.workspace)
    return run_harness_loop(
        workspace=ws,
        bug_description=req.bug_description,
        test_cmd=req.test_cmd,
        max_attempts=req.max_attempts,
        model=req.model,
    )


@app.get("/api/clusters", dependencies=[Depends(require_api_key)])
def api_clusters() -> list[dict]:
    return SignatureStore().cluster_failures()


@app.get("/api/runs", dependencies=[Depends(require_api_key)])
def api_runs(limit: int = 20) -> list[dict]:
    return SignatureStore().list_runs(limit=limit)


@app.get("/api/runs/{run_id}", dependencies=[Depends(require_api_key)])
def api_get_run(run_id: str) -> dict:
    saved = SignatureStore().get_run(run_id)
    if not saved:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    return saved


@app.post("/api/runs/{run_id}/replay", dependencies=[Depends(require_api_key)])
def api_replay_run(run_id: str) -> dict:
    saved = SignatureStore().get_run(run_id)
    if not saved:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")
    ws = _resolve_workspace(saved["workspace"])
    current = verify_workspace(ws)
    return {
        "saved_run": saved,
        "current_verification": {
            "passed": current.passed,
            "stage": current.stage,
            "returncode": current.returncode,
            "output": current.combined_output[:3000],
        },
    }


@app.post("/api/similarity", dependencies=[Depends(require_api_key)])
def api_similarity(req: SimilarityRequest) -> dict:
    fp_a = winnow_kgrams(req.snippet_a)
    fp_b = winnow_kgrams(req.snippet_b)
    return {
        "similarity": round(jaccard_similarity(fp_a, fp_b), 4),
        "kgrams_a": len(fp_a),
        "kgrams_b": len(fp_b),
    }


def main() -> None:
    port = int(os.getenv("PORT", "8000"))
    uvicorn.run("harness_replay.api:app", host="0.0.0.0", port=port, reload=False)


if __name__ == "__main__":
    main()
