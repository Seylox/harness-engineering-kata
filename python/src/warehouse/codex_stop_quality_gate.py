from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


MAX_FILE_LINES = 150
MAX_CLASS_ATTRIBUTES = 6
QUALITY_GATE_HEADER = "QUALITY GATE FAILED - fix these violations before finishing:"
QUALITY_GATE_FOOTER = "Refactor: extract methods, reduce nesting, split files, introduce constants."


@dataclass(frozen=True)
class StopHookContext:
    cwd: Path
    stop_hook_active: bool


Runner = Callable[..., subprocess.CompletedProcess[str]]


def parse_stop_hook_payload(raw_payload: str) -> StopHookContext | None:
    if not raw_payload.strip():
        return None

    try:
        payload = json.loads(raw_payload)
    except json.JSONDecodeError:
        return None

    cwd_value = payload.get("cwd") or os.getcwd()
    try:
        cwd = Path(cwd_value).resolve()
    except OSError:
        cwd = Path(os.getcwd()).resolve()

    return StopHookContext(
        cwd=cwd,
        stop_hook_active=bool(payload.get("stop_hook_active")),
    )


def find_repo_root(start_path: Path) -> Path | None:
    current = start_path.resolve()
    for candidate in (current, *current.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def run_flake8_checks(python_dir: Path, runner: Runner = subprocess.run) -> list[str]:
    result = runner(
        ["flake8", "src/"],
        cwd=python_dir,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    output = (result.stdout or "") + (result.stderr or "")
    return [line for line in output.splitlines() if line.strip()]


def iter_source_files(src_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in src_dir.rglob("*.py")
        if path.name != "__init__.py"
    )


def check_file_lengths(src_dir: Path, max_lines: int = MAX_FILE_LINES) -> list[str]:
    violations: list[str] = []
    for path in iter_source_files(src_dir):
        line_count = len(path.read_text(encoding="utf-8").splitlines())
        if line_count > max_lines:
            violations.append(
                f"{path.relative_to(src_dir.parent)}:1:1: FILE-LENGTH File has {line_count} lines (max {max_lines})"
            )
    return violations


def count_instance_attributes(class_node: ast.ClassDef) -> set[str]:
    attributes: set[str] = set()
    for child in class_node.body:
        if not isinstance(child, ast.FunctionDef) or child.name != "__init__":
            continue
        for node in ast.walk(child):
            if not isinstance(node, ast.Attribute):
                continue
            if not isinstance(node.ctx, ast.Store):
                continue
            if not isinstance(node.value, ast.Name) or node.value.id != "self":
                continue
            attributes.add(node.attr)
    return attributes


def check_class_attributes(src_dir: Path, max_attributes: int = MAX_CLASS_ATTRIBUTES) -> list[str]:
    violations: list[str] = []
    for path in iter_source_files(src_dir):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue
            attributes = count_instance_attributes(node)
            if len(attributes) > max_attributes:
                violations.append(
                    (
                        f"{path.relative_to(src_dir.parent)}:{node.lineno}:1: CLASS-ATTRS "
                        f"Class {node.name} has {len(attributes)} instance attributes "
                        f"(max {max_attributes}): {sorted(attributes)}"
                    )
                )
    return violations


def collect_quality_violations(repo_root: Path, runner: Runner = subprocess.run) -> list[str]:
    python_dir = repo_root / "python"
    src_dir = python_dir / "src"
    if not python_dir.is_dir() or not src_dir.is_dir():
        return []

    violations: list[str] = []
    violations.extend(run_flake8_checks(python_dir, runner=runner))
    violations.extend(check_file_lengths(src_dir))
    violations.extend(check_class_attributes(src_dir))
    return violations


def format_quality_gate_message(violations: list[str]) -> str:
    return "\n".join(
        [
            QUALITY_GATE_HEADER,
            "",
            *violations,
            "",
            QUALITY_GATE_FOOTER,
        ]
    )


def main(
    stdin: str | None = None,
    stdout: object | None = None,
    stderr: object | None = None,
    runner: Runner = subprocess.run,
) -> int:
    error_stream = stderr if stderr is not None else sys.stderr
    raw_payload = sys.stdin.read() if stdin is None else stdin
    context = parse_stop_hook_payload(raw_payload)
    if context is not None and context.stop_hook_active:
        return 0

    start_path = context.cwd if context is not None else Path.cwd()
    repo_root = find_repo_root(start_path)
    if repo_root is None:
        return 0

    violations = collect_quality_violations(repo_root, runner=runner)
    if not violations:
        return 0

    print(format_quality_gate_message(violations), file=error_stream)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
