from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .codex_stop_quality_gate_support import (
    MAX_CLASS_ATTRIBUTES,
    MAX_FILE_LINES,
    Runner,
    check_class_attributes,
    check_file_lengths,
    count_instance_attributes,
    run_flake8_checks,
)

QUALITY_GATE_HEADER = "QUALITY GATE FAILED - fix these violations before finishing:"
QUALITY_GATE_FOOTER = "Refactor: extract methods, reduce nesting, split files, introduce constants."
__all__ = [
    "MAX_CLASS_ATTRIBUTES",
    "MAX_FILE_LINES",
    "QUALITY_GATE_FOOTER",
    "QUALITY_GATE_HEADER",
    "StopHookContext",
    "check_class_attributes",
    "check_file_lengths",
    "collect_quality_violations",
    "count_instance_attributes",
    "find_repo_root",
    "format_quality_gate_message",
    "main",
    "parse_stop_hook_payload",
    "run_flake8_checks",
]


@dataclass(frozen=True)
class StopHookContext:
    cwd: Path
    stop_hook_active: bool


def parse_stop_hook_payload(raw_payload: str) -> StopHookContext | None:
    if not raw_payload.strip():
        return None
    payload = _load_payload(raw_payload)
    if payload is None:
        return None
    return StopHookContext(
        cwd=_resolve_cwd(payload.get("cwd")),
        stop_hook_active=bool(payload.get("stop_hook_active")),
    )


def find_repo_root(start_path: Path) -> Path | None:
    current = start_path.resolve()
    return next((candidate for candidate in (current, *current.parents) if (candidate / ".git").exists()), None)


def collect_quality_violations(repo_root: Path, runner: Runner = subprocess.run) -> list[str]:
    python_dir = repo_root / "python"
    src_dir = python_dir / "src"
    if not _python_layout_exists(python_dir, src_dir):
        return []
    return [
        *run_flake8_checks(python_dir, runner=runner),
        *check_file_lengths(src_dir),
        *check_class_attributes(src_dir),
    ]


def format_quality_gate_message(violations: list[str]) -> str:
    return "\n".join([QUALITY_GATE_HEADER, "", *violations, "", QUALITY_GATE_FOOTER])


def main(
    stdin: str | None = None,
    stdout: object | None = None,
    stderr: object | None = None,
    runner: Runner = subprocess.run,
) -> int:
    error_stream = stderr if stderr is not None else sys.stderr
    repo_root = _repo_root_from_payload(sys.stdin.read() if stdin is None else stdin)
    if repo_root is None:
        return 0
    violations = collect_quality_violations(repo_root, runner=runner)
    if violations:
        print(format_quality_gate_message(violations), file=error_stream)
    return 2 if violations else 0


def _load_payload(raw_payload: str) -> dict[str, object] | None:
    try:
        return json.loads(raw_payload)
    except json.JSONDecodeError:
        return None


def _resolve_cwd(cwd_value: object) -> Path:
    raw_cwd = cwd_value if isinstance(cwd_value, str) and cwd_value else os.getcwd()
    try:
        return Path(raw_cwd).resolve()
    except OSError:
        return Path(os.getcwd()).resolve()


def _python_layout_exists(python_dir: Path, src_dir: Path) -> bool:
    return python_dir.is_dir() and src_dir.is_dir()


def _repo_root_from_payload(raw_payload: str) -> Path | None:
    context = parse_stop_hook_payload(raw_payload)
    if context is not None and context.stop_hook_active:
        return None
    start_path = context.cwd if context is not None else Path.cwd()
    return find_repo_root(start_path)


if __name__ == "__main__":
    raise SystemExit(main())
