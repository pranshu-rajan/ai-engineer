from pathlib import Path

from harness_replay.mcp_server import compare_code_similarity_tool, verify_workspace_tool
from harness_replay.sandbox import WorkspaceSnapshot, make_workspace_tools
from harness_replay.signature import (
    SignatureStore,
    compute_signature,
    jaccard_similarity,
    winnow_kgrams,
)


def test_signature_normalizes_paths_and_lines():
    err1 = r"C:\Users\dev\app\main.cpp:42:10: error: 'x' was not declared at 0x7ff01"
    err2 = "/home/ci/repo/main.cpp:99:3: error: 'x' was not declared at 0x1234abcd"
    assert compute_signature(err1) == compute_signature(err2)


def test_winnow_similarity():
    a = "def add(x, y): return x + y"
    b = "def add(x, y): return x + y"
    c = "class NetworkClient: pass"
    assert jaccard_similarity(winnow_kgrams(a), winnow_kgrams(b)) == 1.0
    assert jaccard_similarity(winnow_kgrams(a), winnow_kgrams(c)) < 0.3


def test_signature_store_cluster_and_match(tmp_path: Path):
    store = SignatureStore(db_path=tmp_path / "test.db")
    store.record_run(
        run_id="r1",
        workspace="/repo",
        bug_description="off by one",
        error_text="AssertionError at main.py:12",
        status="passed",
        attempts=1,
        patch_summary="Changed range(1, n) to range(1, n + 1)",
        eval_score=1.0,
    )
    store.record_run(
        run_id="r2",
        workspace="/repo2",
        bug_description="off by one again",
        error_text="AssertionError at main.py:88",
        status="rolled_back",
        attempts=3,
    )

    matches = store.find_matching_fixes("AssertionError at main.py:55")
    assert len(matches) == 1
    assert matches[0]["run_id"] == "r1"

    clusters = store.cluster_failures()
    assert len(clusters) == 1
    assert clusters[0]["occurrences"] == 2
    assert clusters[0]["resolved_count"] == 1


def test_workspace_snapshot_rollback_and_tools(tmp_path: Path):
    f = tmp_path / "demo.py"
    f.write_text("def f():\n    return 1\n", encoding="utf-8")

    snap = WorkspaceSnapshot(tmp_path)
    tools = make_workspace_tools(tmp_path)

    assert "not found" in tools["search_in_file"]("../../.env", "")
    res = tools["replace_line"]("demo.py", 2, "return 42")
    assert "after : return 42" in res
    assert "return 42" in f.read_text(encoding="utf-8")

    snap.rollback()
    snap.cleanup()
    assert "return 1" in f.read_text(encoding="utf-8")


def test_mcp_tools_offline(tmp_path: Path):
    sample = Path(__file__).resolve().parents[1] / "sample_workspace"
    ver = verify_workspace_tool(str(sample), "pytest -q")
    assert ver["passed"] is False
    assert ver["signature_id"] != ""

    sim = compare_code_similarity_tool("for i in range(n): pass", "for i in range(n): pass")
    assert sim["similarity"] == 1.0
