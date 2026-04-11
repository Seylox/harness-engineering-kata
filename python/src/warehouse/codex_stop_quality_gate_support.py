from __future__ import annotations

import ast
import subprocess
from pathlib import Path
from typing import Callable

MAX_FILE_LINES = 150
MAX_CLASS_ATTRIBUTES = 6
FLAKE8_COMMAND = ["flake8", "src/"]
Runner = Callable[..., subprocess.CompletedProcess[str]]


def run_flake8_checks(python_dir: Path, runner: Runner = subprocess.run) -> list[str]:
    result = runner(
        FLAKE8_COMMAND,
        cwd=python_dir,
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    return _output_lines(result)


def iter_source_files(src_dir: Path) -> list[Path]:
    return sorted(path for path in src_dir.rglob("*.py") if path.name != "__init__.py")


def check_file_lengths(src_dir: Path, max_lines: int = MAX_FILE_LINES) -> list[str]:
    return [
        (
            f"{path.relative_to(src_dir.parent)}:1:1: FILE-LENGTH "
            f"File has {line_count} lines (max {max_lines})"
        )
        for path in iter_source_files(src_dir)
        for line_count in [len(path.read_text(encoding="utf-8").splitlines())]
        if line_count > max_lines
    ]


def count_instance_attributes(class_node: ast.ClassDef) -> set[str]:
    init_method = _init_method(class_node)
    if init_method is None:
        return set()
    return {
        node.attr
        for node in ast.walk(init_method)
        if _is_self_store(node)
    }


def check_class_attributes(src_dir: Path, max_attributes: int = MAX_CLASS_ATTRIBUTES) -> list[str]:
    violations: list[str] = []
    for path in iter_source_files(src_dir):
        violations.extend(_class_attribute_violations(path, src_dir, max_attributes))
    return violations


def _output_lines(result: subprocess.CompletedProcess[str]) -> list[str]:
    output = (result.stdout or "") + (result.stderr or "")
    return [line for line in output.splitlines() if line.strip()]


def _init_method(class_node: ast.ClassDef) -> ast.FunctionDef | None:
    return next(
        (
            child
            for child in class_node.body
            if isinstance(child, ast.FunctionDef) and child.name == "__init__"
        ),
        None,
    )


def _is_self_store(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.ctx, ast.Store)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    )


def _class_attribute_violations(path: Path, src_dir: Path, max_attributes: int) -> list[str]:
    tree = _parse_module(path)
    if tree is None:
        return []
    return [
        _class_attribute_violation(path, src_dir, node, max_attributes)
        for node in ast.walk(tree)
        if isinstance(node, ast.ClassDef)
        if len(count_instance_attributes(node)) > max_attributes
    ]


def _parse_module(path: Path) -> ast.AST | None:
    try:
        return ast.parse(path.read_text(encoding="utf-8"))
    except SyntaxError:
        return None


def _class_attribute_violation(
    path: Path,
    src_dir: Path,
    node: ast.ClassDef,
    max_attributes: int,
) -> str:
    attributes = count_instance_attributes(node)
    return (
        f"{path.relative_to(src_dir.parent)}:{node.lineno}:1: CLASS-ATTRS "
        f"Class {node.name} has {len(attributes)} instance attributes "
        f"(max {max_attributes}): {sorted(attributes)}"
    )
