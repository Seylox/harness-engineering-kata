from __future__ import annotations

import io
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from warehouse.codex_stop_quality_gate import (
    MAX_CLASS_ATTRIBUTES,
    MAX_FILE_LINES,
    QUALITY_GATE_FOOTER,
    QUALITY_GATE_HEADER,
    check_class_attributes,
    check_file_lengths,
    collect_quality_violations,
    count_instance_attributes,
    find_repo_root,
    format_quality_gate_message,
    main,
    parse_stop_hook_payload,
    run_flake8_checks,
)


class ParseStopHookPayloadTests(unittest.TestCase):
    def test_returns_none_for_invalid_json(self) -> None:
        self.assertIsNone(parse_stop_hook_payload("not-json"))

    def test_reads_cwd_and_stop_hook_state(self) -> None:
        payload = json.dumps({"cwd": "/tmp/example", "stop_hook_active": True})

        context = parse_stop_hook_payload(payload)

        self.assertIsNotNone(context)
        assert context is not None
        self.assertEqual(Path("/tmp/example").resolve(), context.cwd)
        self.assertTrue(context.stop_hook_active)


class FindRepoRootTests(unittest.TestCase):
    def test_finds_parent_directory_with_git_marker(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            (repo_root / ".git").write_text("gitdir: /tmp/worktree\n", encoding="utf-8")
            nested = repo_root / "python" / "src"
            nested.mkdir(parents=True)

            resolved = find_repo_root(nested)

            self.assertEqual(repo_root.resolve(), resolved)


class RunFlake8ChecksTests(unittest.TestCase):
    def test_returns_stdout_and_stderr_lines(self) -> None:
        def fake_runner(*_: object, **__: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(
                ["flake8", "src/"],
                1,
                "src/app.py:1:1: CFQ001 too long\n",
                "flake8: command not found\n",
            )

        violations = run_flake8_checks(Path("/repo/python"), runner=fake_runner)

        self.assertEqual(
            [
                "src/app.py:1:1: CFQ001 too long",
                "flake8: command not found",
            ],
            violations,
        )


class FileLengthChecksTests(unittest.TestCase):
    def test_reports_files_over_the_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            src_dir = Path(temp_dir) / "src"
            src_dir.mkdir()
            overlong_file = src_dir / "module.py"
            overlong_file.write_text("x = 1\n" * (MAX_FILE_LINES + 1), encoding="utf-8")

            violations = check_file_lengths(src_dir)

        self.assertEqual(
            [f"src/module.py:1:1: FILE-LENGTH File has {MAX_FILE_LINES + 1} lines (max {MAX_FILE_LINES})"],
            violations,
        )

    def test_skips_init_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            src_dir = Path(temp_dir) / "src"
            src_dir.mkdir()
            (src_dir / "__init__.py").write_text("x = 1\n" * (MAX_FILE_LINES + 10), encoding="utf-8")

            self.assertEqual([], check_file_lengths(src_dir))


class ClassAttributeChecksTests(unittest.TestCase):
    def test_counts_only_self_assignments_in_init(self) -> None:
        import ast

        class_node = next(node for node in ast.walk(ast.parse("""
class Example:
    def __init__(self):
        self.alpha = 1
        self.beta = 2
        other.gamma = 3

    def update(self):
        self.delta = 4
""")) if isinstance(node, ast.ClassDef))

        self.assertEqual({"alpha", "beta"}, count_instance_attributes(class_node))

    def test_reports_classes_over_the_limit(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            src_dir = Path(temp_dir) / "src"
            src_dir.mkdir()
            attrs = "\n".join(f"        self.attr_{index} = {index}" for index in range(MAX_CLASS_ATTRIBUTES + 1))
            (src_dir / "module.py").write_text(
                f"class Example:\n    def __init__(self):\n{attrs}\n",
                encoding="utf-8",
            )

            violations = check_class_attributes(src_dir)

        self.assertEqual(
            [
                "src/module.py:1:1: CLASS-ATTRS Class Example has "
                f"{MAX_CLASS_ATTRIBUTES + 1} instance attributes (max {MAX_CLASS_ATTRIBUTES}): "
                f"{[f'attr_{index}' for index in range(MAX_CLASS_ATTRIBUTES + 1)]}"
            ],
            violations,
        )

    def test_ignores_syntax_errors(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            src_dir = Path(temp_dir) / "src"
            src_dir.mkdir()
            (src_dir / "broken.py").write_text("class Example(\n", encoding="utf-8")

            self.assertEqual([], check_class_attributes(src_dir))


class CollectQualityViolationsTests(unittest.TestCase):
    def test_combines_flake8_and_custom_checks(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            src_dir = repo_root / "python" / "src"
            src_dir.mkdir(parents=True)
            attrs = "\n".join(f"        self.attr_{index} = {index}" for index in range(MAX_CLASS_ATTRIBUTES + 1))
            overlong_body = "value = 1\n" * (MAX_FILE_LINES + 1)
            (src_dir / "module.py").write_text(
                "class Example:\n"
                "    def __init__(self):\n"
                f"{attrs}\n\n"
                f"{overlong_body}",
                encoding="utf-8",
            )

            def fake_runner(*_: object, **__: object) -> subprocess.CompletedProcess[str]:
                return subprocess.CompletedProcess(
                    ["flake8", "src/"],
                    1,
                    "src/module.py:1:1: CFQ001 too long\n",
                    "",
                )

            violations = collect_quality_violations(repo_root, runner=fake_runner)

        self.assertEqual("src/module.py:1:1: CFQ001 too long", violations[0])
        self.assertIn("FILE-LENGTH", violations[1])
        self.assertIn("CLASS-ATTRS", violations[2])

    def test_returns_empty_when_python_directory_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            self.assertEqual([], collect_quality_violations(Path(temp_dir)))


class FormatQualityGateMessageTests(unittest.TestCase):
    def test_formats_header_violations_and_footer(self) -> None:
        message = format_quality_gate_message(["one", "two"])

        self.assertEqual(
            f"{QUALITY_GATE_HEADER}\n\none\ntwo\n\n{QUALITY_GATE_FOOTER}",
            message,
        )


class MainTests(unittest.TestCase):
    def test_skips_nested_stop_hook_invocations(self) -> None:
        stderr = io.StringIO()
        payload = json.dumps({"cwd": "/tmp/repo", "stop_hook_active": True})

        exit_code = main(stdin=payload, stderr=stderr)

        self.assertEqual(0, exit_code)
        self.assertEqual("", stderr.getvalue())

    def test_returns_zero_when_no_violations_exist(self) -> None:
        stderr = io.StringIO()

        def fake_runner(*_: object, **__: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(["flake8", "src/"], 0, "", "")

        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            (repo_root / ".git").write_text("gitdir: /tmp/worktree\n", encoding="utf-8")
            src_dir = repo_root / "python" / "src"
            src_dir.mkdir(parents=True)
            (src_dir / "module.py").write_text("value = 1\n", encoding="utf-8")

            exit_code = main(stdin=json.dumps({"cwd": str(src_dir), "stop_hook_active": False}), stderr=stderr, runner=fake_runner)

        self.assertEqual(0, exit_code)
        self.assertEqual("", stderr.getvalue())

    def test_returns_two_and_reports_violations(self) -> None:
        stderr = io.StringIO()

        def fake_runner(*_: object, **__: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(["flake8", "src/"], 1, "src/module.py:1:1: CFQ001 too long\n", "")

        with tempfile.TemporaryDirectory() as temp_dir:
            repo_root = Path(temp_dir)
            (repo_root / ".git").write_text("gitdir: /tmp/worktree\n", encoding="utf-8")
            src_dir = repo_root / "python" / "src"
            src_dir.mkdir(parents=True)
            (src_dir / "module.py").write_text("value = 1\n", encoding="utf-8")

            exit_code = main(stdin=json.dumps({"cwd": str(repo_root), "stop_hook_active": False}), stderr=stderr, runner=fake_runner)

        self.assertEqual(2, exit_code)
        self.assertIn(QUALITY_GATE_HEADER, stderr.getvalue())
        self.assertIn("src/module.py:1:1: CFQ001 too long", stderr.getvalue())
        self.assertIn(QUALITY_GATE_FOOTER, stderr.getvalue())

    def test_returns_zero_when_repo_root_cannot_be_found(self) -> None:
        stderr = io.StringIO()

        exit_code = main(
            stdin=json.dumps({"cwd": "/tmp/no-repo", "stop_hook_active": False}),
            stderr=stderr,
        )

        self.assertEqual(0, exit_code)
        self.assertEqual("", stderr.getvalue())


if __name__ == "__main__":
    unittest.main()
