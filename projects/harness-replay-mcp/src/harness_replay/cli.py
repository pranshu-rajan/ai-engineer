"""CLI entrypoint for running deterministic checks, LangGraph repairs, and failure clustering."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from harness_replay.graph import run_harness_loop
from harness_replay.sandbox import verify_workspace
from harness_replay.signature import SignatureStore, compute_signature


def main() -> None:
    parser = argparse.ArgumentParser(prog="harness-cli")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ver = sub.add_parser("verify", help="Run deterministic verification on a workspace")
    p_ver.add_argument("workspace", help="Path to workspace directory")
    p_ver.add_argument("--cmd", default="", help="Optional custom test command")

    p_fix = sub.add_parser("fix", help="Run the LangGraph verify-patch-rollback loop")
    p_fix.add_argument("workspace", help="Path to workspace directory")
    p_fix.add_argument("bug", help="Bug description")
    p_fix.add_argument("--cmd", default="", help="Optional custom test command")
    p_fix.add_argument("--max-attempts", type=int, default=3)

    sub.add_parser("clusters", help="Show deterministic failure signature clusters")
    sub.add_parser("runs", help="List recent harness runs")

    args = parser.parse_args()
    if args.command == "verify":
        res = verify_workspace(Path(args.workspace), args.cmd or None)
        print(
            json.dumps(
                {
                    "passed": res.passed,
                    "stage": res.stage,
                    "returncode": res.returncode,
                    "signature_id": compute_signature(res.combined_output) if not res.passed else "",
                    "output": res.combined_output,
                },
                indent=2,
            )
        )
    elif args.command == "fix":
        out = run_harness_loop(
            workspace=args.workspace,
            bug_description=args.bug,
            test_cmd=args.cmd,
            max_attempts=args.max_attempts,
        )
        print(json.dumps(out, indent=2))
    elif args.command == "clusters":
        print(json.dumps(SignatureStore().cluster_failures(), indent=2))
    elif args.command == "runs":
        print(json.dumps(SignatureStore().list_runs(), indent=2))


if __name__ == "__main__":
    main()
