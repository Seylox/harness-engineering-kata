import io
import unittest
from contextlib import redirect_stdout

from main import main


class MainTest(unittest.TestCase):
    def test_runs_explicit_commands(self):
        output = io.StringIO()

        with redirect_stdout(output):
            main(["--command", "SELL;alice;STAPLER;2", "--command", "COUNT;STAPLER"])

        report = output.getvalue()
        self.assertIn("orders shipped: 1", report)
        self.assertIn("count STAPLER onHand=2 reserved=0 available=2", report)
