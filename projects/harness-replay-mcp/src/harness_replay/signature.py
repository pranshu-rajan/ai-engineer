"""Deterministic failure-signature fingerprinting & SQLite replay store.

Adapts the zero-cost pre-filtering philosophy from ai-proctor:
normalize compiler/test diagnostics and hash them before spending LLM tokens.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_DB_PATH = Path(
    os.getenv("HARNESS_DB_PATH", str(Path.home() / ".harness-replay" / "history.db"))
)

_LINE_COL_RE = re.compile(r":\d+(?::\d+)?")
_HEX_ADDR_RE = re.compile(r"0x[0-9a-fA-F]+")
_WIN_PATH_RE = re.compile(r"[A-Za-z]:\\[^\s:]+\\([^\s:\\]+)")
_POSIX_PATH_RE = re.compile(r"/[^\s:]+/([^\s/:]+)")
_WHITESPACE_RE = re.compile(r"\s+")


def normalize_error(error_text: str) -> str:
    """Strip volatile paths, line numbers, and hex addresses from error output."""
    text = error_text.strip().lower()
    text = _WIN_PATH_RE.sub(r"<path>/\1", text)
    text = _POSIX_PATH_RE.sub(r"<path>/\1", text)
    text = _LINE_COL_RE.sub(":<line>", text)
    text = _HEX_ADDR_RE.sub("<addr>", text)
    text = _WHITESPACE_RE.sub(" ", text)
    return text[:1000]


def compute_signature(error_text: str) -> str:
    """Return a short deterministic SHA-256 signature for a normalized error."""
    normalized = normalize_error(error_text)
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest()[:16]


def winnow_kgrams(text: str, k: int = 5, window: int = 4) -> set[str]:
    """Compute winnowed k-gram hashes over whitespace-normalized tokens."""
    tokens = re.findall(r"[a-zA-Z_][a-zA-Z0-9_]*|\d+|[^\s\w]", text)
    if len(tokens) < k:
        return {hashlib.md5(" ".join(tokens).encode()).hexdigest()[:12]} if tokens else set()

    hashes = [
        hashlib.md5(" ".join(tokens[i : i + k]).encode()).hexdigest()[:12]
        for i in range(len(tokens) - k + 1)
    ]
    if len(hashes) <= window:
        return set(hashes)

    selected: set[str] = set()
    for i in range(len(hashes) - window + 1):
        selected.add(min(hashes[i : i + window]))
    return selected


def jaccard_similarity(a: set[str], b: set[str]) -> float:
    """Compute Jaccard similarity between two winnowed fingerprint sets."""
    if not a and not b:
        return 1.0
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


class SignatureStore:
    """SQLite-backed store for failure signatures, patches, and replay checkpoints."""

    def __init__(self, db_path: Path | None = None) -> None:
        env_db = os.getenv("HARNESS_DB_PATH", "").strip()
        self.db_path = db_path or (Path(env_db) if env_db else DEFAULT_DB_PATH)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    workspace TEXT NOT NULL,
                    bug_description TEXT NOT NULL,
                    signature_id TEXT NOT NULL,
                    normalized_error TEXT NOT NULL,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    patch_summary TEXT,
                    eval_score REAL,
                    trace_id TEXT,
                    state_json TEXT,
                    created_at TEXT NOT NULL
                )
                """
            )

    def record_run(
        self,
        *,
        run_id: str,
        workspace: str,
        bug_description: str,
        error_text: str,
        status: str,
        attempts: int,
        patch_summary: str = "",
        eval_score: float | None = None,
        trace_id: str | None = None,
        state: dict | None = None,
    ) -> str:
        """Persist a harness run and return its deterministic failure signature ID."""
        norm = normalize_error(error_text)
        sig = compute_signature(error_text)
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO runs (
                    run_id, workspace, bug_description, signature_id, normalized_error,
                    status, attempts, patch_summary, eval_score, trace_id, state_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    workspace,
                    bug_description,
                    sig,
                    norm,
                    status,
                    attempts,
                    patch_summary,
                    eval_score,
                    trace_id,
                    json.dumps(state or {}),
                    now,
                ),
            )
        return sig

    def find_matching_fixes(self, error_text: str) -> list[dict]:
        """Find historical resolved runs that share the exact same failure signature."""
        sig = compute_signature(error_text)
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, bug_description, patch_summary, eval_score, created_at
                FROM runs
                WHERE signature_id = ? AND status = 'passed'
                ORDER BY created_at DESC
                LIMIT 5
                """,
                (sig,),
            ).fetchall()
        return [dict(r) for r in rows]

    def cluster_failures(self) -> list[dict]:
        """Group all recorded runs by failure signature for regression triage."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    signature_id,
                    normalized_error,
                    COUNT(*) as occurrences,
                    SUM(CASE WHEN status = 'passed' THEN 1 ELSE 0 END) as resolved_count,
                    MAX(created_at) as last_seen
                FROM runs
                GROUP BY signature_id, normalized_error
                ORDER BY occurrences DESC, last_seen DESC
                """
            ).fetchall()
        return [dict(r) for r in rows]

    def get_run(self, run_id: str) -> dict | None:
        """Retrieve a specific run and its saved state for replay."""
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if not row:
            return None
        data = dict(row)
        data["state"] = json.loads(data.pop("state_json") or "{}")
        return data

    def list_runs(self, limit: int = 20) -> list[dict]:
        """List recent harness runs."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT run_id, workspace, signature_id, status, attempts, eval_score, created_at
                FROM runs
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [dict(r) for r in rows]
