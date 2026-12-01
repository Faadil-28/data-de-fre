import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent


class ExportCheckCLI(unittest.TestCase):
    def run_cli(self, baseline, current, *options):
        with tempfile.TemporaryDirectory() as directory:
            paths = [Path(directory) / name for name in ("before.csv", "after.csv")]
            for path, content in zip(paths, (baseline, current)):
                path.write_bytes(content.encode("utf-8"))
            return subprocess.run([sys.executable, str(ROOT / "exportcheck.py"), *paths, *options],
                                  text=True, capture_output=True)

    def test_demo_findings_and_gate(self):
        demo = ROOT / "examples"
        result = self.run_cli((demo / "baseline.csv").read_text(), (demo / "current.csv").read_text(),
                              "--fail-on-drift")
        self.assertEqual(result.returncode, 1)
        report = json.loads(result.stdout)
        self.assertEqual(report["current"]["rows"], 4)
        self.assertEqual({f["rule"] for f in report["findings"]},
                         {"removed_column", "added_column", "numeric_drift", "blank_increase"})

    def test_quoted_multiline_bom_and_reordered_columns(self):
        result = self.run_cli('\ufefflabel;n\n"A;B\nC";2\n', 'n;label;extra\n3;D;4\n',
                              "--delimiter", ";", "--fail-on-drift")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)["status"], "pass")

    def test_threshold_boundary(self):
        for threshold, status in [(50, "review"), (51, "pass")]:
            result = self.run_cli("a,b\n1,x\n2,x\n", "a,b\n1,x\n2, \n",
                                  "--blank-threshold", str(threshold))
            self.assertEqual(json.loads(result.stdout)["status"], status)

    def test_header_only_and_zero_reference_rows(self):
        empty = self.run_cli("x\n1\n", "x\n", "--fail-on-drift")
        self.assertEqual(empty.returncode, 1)
        self.assertEqual(json.loads(empty.stdout)["findings"][0]["rule"], "empty_export")
        populated = self.run_cli("x\n", "x\n2\n", "--fail-on-drift")
        self.assertEqual(populated.returncode, 0)

    def test_malformed_input(self):
        for content in ["", "a,a\n", "a, \n", "x\ny,z\n", 'x\n"unclosed']:
            with self.subTest(content=content):
                result = self.run_cli("x\n1\n", content)
                self.assertEqual(result.returncode, 2)
                self.assertFalse(result.stdout)

    def test_report_escapes_schema_and_excludes_raw_values(self):
        result = self.run_cli("a\nprivate-value\n", "<tag>\nother-value\n", "--format", "html")
        self.assertEqual(result.returncode, 0)
        self.assertIn("&lt;tag&gt;", result.stdout)
        self.assertNotIn("<tag>", result.stdout)
        self.assertNotIn("private-value", result.stdout)


if __name__ == "__main__":
    unittest.main()
