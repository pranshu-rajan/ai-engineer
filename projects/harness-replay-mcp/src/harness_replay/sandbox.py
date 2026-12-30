"""Deterministic verification harness, safe workspace tools, and atomic rollback."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

CODE_EXTENSIONS = {".cpp", ".cc", ".c", ".h", ".hpp", ".py", ".ts", ".js"}


@dataclass
class VerificationResult:
    """Structured outcome from a deterministic compiler/test check."""

    passed: bool
    stage: str  # "compile" | "test" | "command"
    returncode: int
    stdout: str
    stderr: str

    @property
    def combined_output(self) -> str:
        parts = [p.strip() for p in (self.stdout, self.stderr) if p and p.strip()]
        return "\n".join(parts)


class WorkspaceSnapshot:
    """Captures a pristine copy of a workspace and restores it on rollback."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = workspace.resolve()
        self._tmpdir = tempfile.TemporaryDirectory(prefix="harness_snap_")
        self._backup_dir = Path(self._tmpdir.name) / "workspace"
        shutil.copytree(
            self.workspace,
            self._backup_dir,
            ignore=shutil.ignore_patterns(".venv", "__pycache__", ".git", "*.exe", "*.out"),
        )

    def rollback(self) -> None:
        """Restore workspace files to the exact pre-run snapshot."""
        for item in list(self.workspace.iterdir()):
            if item.name in {".venv", ".git"}:
                continue
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
        shutil.copytree(self._backup_dir, self.workspace, dirs_exist_ok=True)

    def cleanup(self) -> None:
        self._tmpdir.cleanup()


def list_code_files(workspace: Path) -> list[Path]:
    """Return sorted source files inside workspace, skipping virtualenvs and caches."""
    ignored = {".venv", "__pycache__", ".git", "node_modules"}
    files: list[Path] = []
    for p in sorted(workspace.rglob("*")):
        if any(part in ignored for part in p.parts):
            continue
        if p.is_file() and p.suffix in CODE_EXTENSIONS:
            files.append(p)
    return files


def make_workspace_tools(workspace: Path) -> dict:
    """Create sandboxed file-inspection and surgical-edit tools scoped to workspace."""
    root = workspace.resolve()

    def _rel(path: Path) -> str:
        return path.relative_to(root).as_posix()

    def _resolve(path: str) -> Path | None:
        full = (root / path).resolve()
        if not full.is_relative_to(root) or not full.is_file():
            return None
        return full

    def _read_lines(full: Path) -> list[str]:
        with open(full, encoding="utf-8", newline="") as f:
            return f.read().splitlines(keepends=True)

    def search_files(keyword: str = "") -> str:
        files = list_code_files(root)
        if not files:
            return "The workspace has no supported code files."
        found = []
        for f in files:
            content = f.read_text(encoding="utf-8", errors="replace")
            hits = content.lower().count(keyword.lower()) if keyword else 0
            if not keyword or hits or keyword.lower() in f.name.lower():
                found.append(f"{_rel(f)} ({hits} matches)" if keyword else _rel(f))
        if not found:
            return "No matches. All code files:\n" + "\n".join(_rel(f) for f in files)
        return "\n".join(found)

    def search_in_file(path: str, keyword: str = "") -> str:
        full = _resolve(path)
        if full is None:
            return f"File '{path}' not found inside workspace."
        lines = [line.rstrip("\r\n") for line in _read_lines(full)]
        matches = [
            (n, line) for n, line in enumerate(lines, 1) if keyword.lower() in line.lower()
        ]
        if not matches:
            return f"'{keyword}' not found in {path}."
        return "\n".join(f"{n:>4}: {line}" for n, line in matches)

    def replace_line(path: str, line_number: int, new_line: str) -> str:
        full = _resolve(path)
        if full is None:
            return f"File '{path}' not found inside workspace."
        if "\n" in new_line or "\r" in new_line:
            return "new_line must be a single line without newline characters."

        lines = _read_lines(full)
        idx = int(line_number)
        if not 1 <= idx <= len(lines):
            return f"{path} has {len(lines)} lines; line {idx} is out of range."

        old = lines[idx - 1]
        old_text = old.rstrip("\r\n")
        ending = old[len(old_text) :]
        if new_line.strip() and not new_line[0].isspace():
            indent = old_text[: len(old_text) - len(old_text.lstrip())]
            new_line = indent + new_line

        lines[idx - 1] = new_line + ending
        with open(full, "w", encoding="utf-8", newline="") as f:
            f.writelines(lines)
        return (
            f"Line {idx} of {path} replaced.\n"
            f"before: {old_text.strip()}\n"
            f"after : {new_line.strip()}"
        )

    return {
        "search_files": search_files,
        "search_in_file": search_in_file,
        "replace_line": replace_line,
    }


def verify_workspace(
    workspace: Path,
    test_cmd: str | None = None,
    timeout: int = 20,
) -> VerificationResult:
    """Run deterministic verification in workspace (explicit command, C++ g++, or pytest)."""
    root = workspace.resolve()

    if test_cmd:
        try:
            proc = subprocess.run(
                test_cmd,
                cwd=root,
                shell=True,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return VerificationResult(
                passed=proc.returncode == 0,
                stage="command",
                returncode=proc.returncode,
                stdout=proc.stdout,
                stderr=proc.stderr,
            )
        except subprocess.TimeoutExpired:
            return VerificationResult(
                passed=False,
                stage="command",
                returncode=-1,
                stdout="",
                stderr=f"Command timed out after {timeout}s.",
            )

    cpp_files = [p for p in list_code_files(root) if p.suffix in {".cpp", ".cc"}]
    if cpp_files:
        binary = root / "harness_check.exe"
        compile_cmd = ["g++", "-std=c++17", *[str(p) for p in cpp_files], "-o", str(binary)]
        try:
            comp = subprocess.run(
                compile_cmd, cwd=root, capture_output=True, text=True, timeout=timeout
            )
        except FileNotFoundError:
            return VerificationResult(
                passed=False,
                stage="compile",
                returncode=-1,
                stdout="",
                stderr="g++ not found on PATH.",
            )
        if comp.returncode != 0:
            return VerificationResult(
                passed=False,
                stage="compile",
                returncode=comp.returncode,
                stdout=comp.stdout,
                stderr=comp.stderr,
            )
        try:
            run = subprocess.run(
                [str(binary)], cwd=root, capture_output=True, text=True, timeout=timeout
            )
            return VerificationResult(
                passed=run.returncode == 0,
                stage="test",
                returncode=run.returncode,
                stdout=run.stdout,
                stderr=run.stderr,
            )
        finally:
            if binary.exists():
                binary.unlink()

    py_files = [p for p in list_code_files(root) if p.suffix == ".py"]
    if py_files:
        proc = subprocess.run(
            ["pytest", "-q"], cwd=root, capture_output=True, text=True, timeout=timeout
        )
        return VerificationResult(
            passed=proc.returncode == 0,
            stage="test",
            returncode=proc.returncode,
            stdout=proc.stdout,
            stderr=proc.stderr,
        )

    return VerificationResult(
        passed=False,
        stage="command",
        returncode=-1,
        stdout="",
        stderr="No C++ or Python files found and no test_cmd provided.",
    )
