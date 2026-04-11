from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


REVIEWER_PROMPT = """Spawn the `quality_reviewer` subagent, wait for it to finish, and then return only the subagent's final JSON result.

The subagent must:
1. Run the quality check: `cd python && flake8 src/`
2. For each violation, read the offending function and assess whether it genuinely needs refactoring
3. If there are real violations that should be fixed:
   - Return decision "block" with a specific, actionable reason: name the function, explain the problem, suggest the refactoring (for example, extract a helper that owns one responsibility)
4. If the code is clean or violations are minor, unavoidable, or tooling is unavailable:
   - Return decision "allow"

Constraints:
- Work from the repository root.
- Do not modify files.
- Return only JSON matching the provided schema.
- Do not block for trivial issues.
"""


@dataclass(frozen=True)
class StopHookContext:
    cwd: Path
    stop_hook_active: bool


@dataclass(frozen=True)
class ReviewDecision:
    decision: str
    reason: str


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


def build_reviewer_command(repo_root: Path, output_path: Path) -> list[str]:
    schema_path = repo_root / ".codex" / "hooks" / "reviewer-output.schema.json"
    return [
        "codex",
        "exec",
        "--cd",
        str(repo_root),
        "--sandbox",
        "workspace-write",
        "--disable",
        "codex_hooks",
        "--ephemeral",
        "--color",
        "never",
        "--output-schema",
        str(schema_path),
        "--output-last-message",
        str(output_path),
        "-",
    ]


def parse_reviewer_output(raw_output: str) -> ReviewDecision | None:
    parsed_output = _parse_json(raw_output)
    if parsed_output is None:
        return None
    return _review_decision(parsed_output)


def _parse_json(raw_output: str) -> dict[str, str] | None:
    try:
        return json.loads(raw_output)
    except json.JSONDecodeError:
        return None


def _review_decision(payload: dict[str, str]) -> ReviewDecision | None:
    decision = payload.get("decision")
    reason = payload.get("reason")
    if decision not in {"allow", "block"}:
        return None
    if not isinstance(reason, str) or not reason.strip():
        return None
    return ReviewDecision(decision=decision, reason=reason.strip())


def run_reviewer(repo_root: Path, runner: Runner = subprocess.run) -> ReviewDecision | None:
    with tempfile.TemporaryDirectory(prefix="codex-stop-hook-") as temp_dir:
        output_path = Path(temp_dir) / "reviewer-output.json"
        command = build_reviewer_command(repo_root, output_path)
        result = runner(
            command,
            input=REVIEWER_PROMPT,
            text=True,
            capture_output=True,
            timeout=60,
            check=False,
        )
        if result.returncode != 0 or not output_path.exists():
            return None
        return parse_reviewer_output(output_path.read_text(encoding="utf-8"))


def main(stdin: str | None = None, stdout: object | None = None) -> int:
    output_stream = stdout if stdout is not None else sys.stdout
    raw_payload = sys.stdin.read() if stdin is None else stdin
    context = parse_stop_hook_payload(raw_payload)
    decision = None if _should_skip_review(context) else _review_from_context(context)
    if decision is not None and decision.decision == "block":
        print(json.dumps({"decision": "block", "reason": decision.reason}), file=output_stream)
    return 0


def _should_skip_review(context: StopHookContext | None) -> bool:
    return context is not None and context.stop_hook_active


def _review_from_context(context: StopHookContext | None) -> ReviewDecision | None:
    start_path = context.cwd if context is not None else Path.cwd()
    repo_root = find_repo_root(start_path)
    return None if repo_root is None else run_reviewer(repo_root)


if __name__ == "__main__":
    raise SystemExit(main())
