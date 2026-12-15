import json
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def run(*args):
    return subprocess.run([sys.executable, "-m", "bijli_bantwara", *args],
                          cwd=ROOT, capture_output=True, text=True)


class TestCli(unittest.TestCase):
    def test_example_text(self):
        p = run("split", "examples/rooms.csv", "--total-bill", "3240",
                "--main-units", "360", "--flat-rate", "12")
        self.assertIn("pay Rs 1,470.00", p.stdout)
        self.assertIn("exactly the bill", p.stdout)
        self.assertEqual(p.returncode, 1)  # warnings present

    def test_example_json(self):
        p = run("split", "examples/rooms.csv", "--total-bill", "Rs3,240",
                "--main-units", "360", "--format", "json")
        data = json.loads(p.stdout)
        self.assertEqual(data["shares_total"], 3240.0)
        self.assertEqual(data["common_units"], 30.0)

    def test_template(self):
        p = run("template")
        self.assertIn("room,previous,current", p.stdout)
        self.assertEqual(p.returncode, 0)

    def test_missing_file_is_error_2(self):
        p = run("split", "nope.csv", "--total-bill", "100")
        self.assertEqual(p.returncode, 2)


if __name__ == "__main__":
    unittest.main()
