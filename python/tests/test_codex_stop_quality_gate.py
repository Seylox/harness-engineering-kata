from __future__ import annotations

import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from warehouse.codex_stop_quality_gate import (
    REVIEWER_PROMPT,
    ReviewDecision,
    build_reviewer_command,
    find_repo_root,
    main,
    parse_reviewer_output,
    parse_stop_hook_payload,
    run_reviewer,
)

CWD_KEY = "cwd"
STOP_HOOK_ACTIVE_KEY = "stop_hook_active"
REPO_PATH = "/tmp/repo"


class ParseStopHookPayloadTests(unittest.TestCase):
    def test_returns_none_for_invalid_json(self) -> None:
        self.assertIsNone(parse_stop_hook_payload("not-json"))

    def test_reads_cwd_and_stop_hook_state(self) -> None:
        payload = json.dumps({CWD_KEY: "/tmp/example", STOP_HOOK_ACTIVE_KEY: True})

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


class BuildReviewerCommandTests(unittest.TestCase):
    def test_disables_hooks_for_nested_codex_run(self) -> None:
        repo_root = Path("/repo")
        output_path = Path("/tmp/out.json")

        command = build_reviewer_command(repo_root, output_path)

        self.assertIn("--disable", command)
        self.assertIn("codex_hooks", command)
        self.assertIn(str(repo_root / ".codex" / "hooks" / "reviewer-output.schema.json"), command)
        self.assertEqual(str(output_path), command[command.index("--output-last-message") + 1])


class ReviewerPromptTests(unittest.TestCase):
    def test_explicitly_requests_the_quality_reviewer_subagent(self) -> None:
        self.assertIn("Spawn the `quality_reviewer` subagent", REVIEWER_PROMPT)


class ParseReviewerOutputTests(unittest.TestCase):
    def test_accepts_valid_block_response(self) -> None:
        decision = parse_reviewer_output('{"decision":"block","reason":"Extract helper"}')

        self.assertEqual(ReviewDecision(decision="block", reason="Extract helper"), decision)

    def test_rejects_invalid_payload(self) -> None:
        self.assertIsNone(parse_reviewer_output('{"decision":"maybe"}'))


class RunReviewerTests(unittest.TestCase):
    def test_returns_decision_from_nested_codex_run(self) -> None:
        repo_root = Path("/repo")

        def fake_runner(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            output_path = Path(command[command.index("--output-last-message") + 1])
            output_path.write_text(
                '{"decision":"allow","reason":"No meaningful refactor needed"}',
                encoding="utf-8",
            )
            return subprocess.CompletedProcess(command, 0, "", "")

        decision = run_reviewer(repo_root, runner=fake_runner)

        self.assertEqual(
            ReviewDecision(decision="allow", reason="No meaningful refactor needed"),
            decision,
        )

    def test_fails_open_when_nested_codex_run_fails(self) -> None:
        repo_root = Path("/repo")

        def fake_runner(command: list[str], **_: object) -> subprocess.CompletedProcess[str]:
            return subprocess.CompletedProcess(command, 1, "", "failure")

        self.assertIsNone(run_reviewer(repo_root, runner=fake_runner))


class MainTests(unittest.TestCase):
    def test_skips_nested_stop_hook_invocations(self) -> None:
        stdout = io.StringIO()
        payload = json.dumps({CWD_KEY: REPO_PATH, STOP_HOOK_ACTIVE_KEY: True})

        with patch("warehouse.codex_stop_quality_gate.run_reviewer") as run_reviewer_mock:
            exit_code = main(stdin=payload, stdout=stdout)

        self.assertEqual(0, exit_code)
        self.assertEqual("", stdout.getvalue())
        run_reviewer_mock.assert_not_called()

    def test_prints_block_json_when_reviewer_blocks(self) -> None:
        stdout = io.StringIO()
        payload = json.dumps({CWD_KEY: REPO_PATH, STOP_HOOK_ACTIVE_KEY: False})

        with patch("warehouse.codex_stop_quality_gate.find_repo_root", return_value=Path(REPO_PATH)), patch(
            "warehouse.codex_stop_quality_gate.run_reviewer",
            return_value=ReviewDecision(
                decision="block",
                reason="Refactor process_line by extracting SELL handling.",
            ),
        ):
            exit_code = main(stdin=payload, stdout=stdout)

        self.assertEqual(0, exit_code)
        self.assertEqual(
            {
                "decision": "block",
                "reason": "Refactor process_line by extracting SELL handling.",
            },
            json.loads(stdout.getvalue()),
        )

    def test_stays_silent_when_reviewer_allows(self) -> None:
        stdout = io.StringIO()
        payload = json.dumps({CWD_KEY: REPO_PATH, STOP_HOOK_ACTIVE_KEY: False})

        with patch("warehouse.codex_stop_quality_gate.find_repo_root", return_value=Path(REPO_PATH)), patch(
            "warehouse.codex_stop_quality_gate.run_reviewer",
            return_value=ReviewDecision(decision="allow", reason="Looks good"),
        ):
            exit_code = main(stdin=payload, stdout=stdout)

        self.assertEqual(0, exit_code)
        self.assertEqual("", stdout.getvalue())


if __name__ == "__main__":
    unittest.main()
