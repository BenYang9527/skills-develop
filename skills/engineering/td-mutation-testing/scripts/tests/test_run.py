"""Offline regression checks. No tool installation or application dependency required."""

import json
import os
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import run
import tools_local


class LocalCheck(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.enterContext(chdir(self.root))
        self.source = Path("limit.py")
        self.source.write_text("def limit(n): return n >= 1\n")
        Path("test_limit.py").write_text("from limit import limit\n")

    def cli(self, *args):
        proc = subprocess.run(
            [sys.executable, run.__file__, str(self.source), "--test", "test_limit.py", *args],
            env=os.environ | {"XDG_CACHE_HOME": str(self.root / "empty-cache"), "PATH": ""},
            text=True,
            capture_output=True,
            timeout=6,
        )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual(result["status"], "incomplete")
        return result["error"]

    def test_missing_tool_does_not_install(self):
        self.assertIn("--prepare", self.cli("--function", "limit"))
        self.assertFalse(Path("empty-cache").exists())

    def test_locked_pin_cannot_be_overridden(self):
        Path("uv.lock").write_text('[[package]]\nname="mutmut"\nversion="3.8.0"\n')
        self.assertIn("冲突", self.cli("--prepare", "--pin", "3.8.1"))

    def test_scope_must_be_explicit(self):
        self.assertIn("--function", self.cli())
        self.assertEqual(run.scope("1,2-3,2", "a\nb\nc"), [1, 2, 3])
        with self.assertRaises(ValueError):
            run.scope("1-4", "a\nb\nc")

    def test_no_external_path_or_symlink(self):
        Path("linked.py").symlink_to(self.source)
        for path in ("linked.py", "../limit.py", str(self.source.resolve())):
            with self.assertRaises(ValueError):
                run.local_file(path)

    def test_runtime_does_not_inherit_project_switches(self):
        with patch.dict(os.environ, {"ENABLE_EXTERNAL_IO": "1", "SERVICE_TOKEN": "secret"}):
            output = run.command(
                [
                    sys.executable,
                    "-c",
                    "import os; print('ENABLE_EXTERNAL_IO' in os.environ, 'SERVICE_TOKEN' in os.environ)",
                ]
            )
        self.assertEqual(output.strip(), "False False")

    def test_snapshot_protects_hidden_directories_and_preserves_test_source(self):
        Path(".local").mkdir()
        Path(".local/secret").write_text("not a test input")
        Path(".env").write_text("ignored")
        src = Path("test_limit.py")
        src.write_text('loader.spec_from_file_location("test", path)')
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp) / "copy"
            run.snapshot(self.root, work, False)
            self.assertFalse((work / ".local").exists())
            self.assertFalse((work / ".env").exists())
            self.assertEqual((work / src).read_bytes(), src.read_bytes())

    def test_pytest_node_id_does_not_change_the_path(self):
        for suffix in ("::TestLimit::test_upper", ""):
            selector = "test_limit.py" + suffix
            with patch.object(
                sys, "argv", ["run.py", "limit.py", "--test", selector, "--function", "limit"]
            ):
                args = run.arguments()
            self.assertEqual(args.test_file, Path("test_limit.py"))
            self.assertEqual(args.test, selector)
        self.assertIn("pytest", self.cli("--test", "test_limit.py::../other.py", "--file"))

    def test_terminal_states_describe_evidence(self):
        with patch.object(
            sys, "argv", ["run.py", "limit.py", "--test", "test_limit.py", "--replace", ">= 1", "> 1"]
        ):
            args = run.arguments()
        for state in ("test-failed", "survived"):
            with patch.object(run, "targeted", return_value=[(state, "details")]):
                evidence = {}
                self.assertEqual(run.execute(args, evidence), 1)
                self.assertEqual(evidence["status"], state)

    def test_missing_typescript_in_standalone_engine(self):
        self.create_node_toolchain()
        Path("tsconfig.json").write_text("{}")
        with (
            patch.object(tools_local, "CACHE", self.root / "empty"),
            patch.object(shutil, "which", return_value=None),
        ):
            with self.assertRaisesRegex(ValueError, "--prepare"):
                tools_local.resolve(self.root, "stryker", run.command)

    def test_failed_baseline_and_ambiguous_replacement(self):
        self.assertIn("唯一", self.cli("--replace", "unknown", "False"))
        self.assertEqual(self.source.read_text(), "def limit(n): return n >= 1\n")
        with patch.object(
            sys, "argv", ["run.py", "limit.py", "--test", "test_limit.py", "--replace", ">= 1", "> 1"]
        ):
            a = run.arguments()
        with patch.object(run, "command", side_effect=[(0, ""), (1, "baseline")]):
            with self.assertRaisesRegex(ValueError, "基线失败"):
                list(run.targeted(a, self.root))

    def test_direct_restore_after_failure(self):
        with patch.object(
            sys, "argv", ["run.py", "limit.py", "--test", "test_limit.py", "--replace", ">= 1", "> 1"]
        ):
            a = run.arguments()
        with patch.object(run, "command", side_effect=[(0, ""), (0, ""), (1, "syntax"), (0, "")]):
            with self.assertRaisesRegex(ValueError, "可识别"):
                list(run.targeted(a, self.root))
        self.assertIn(">= 1", self.source.read_text())

    def create_node_toolchain(self):
        modules = self.root / "node_modules"
        for name, version in (
            (tools_local.CORE, "10.0.1"),
            (tools_local.RUNNER, "10.0.1"),
            ("vitest", "4.1.12"),
        ):
            path = modules / name
            path.mkdir(parents=True)
            (path / "package.json").write_text(json.dumps({"version": version}))
        script = modules / tools_local.CORE / "bin/stryker.js"
        script.parent.mkdir()
        script.touch()
        return modules

    def test_project_tool_precedes_cache(self):
        modules = self.create_node_toolchain()
        self.assertEqual(tools_local.resolve(self.root, "stryker", run.command), (modules, "10.0.1"))

    def test_empty_or_out_of_scope_is_not_success(self):
        with patch.object(
            sys, "argv", ["run.py", "limit.py", "--test", "test_limit.py", "--function", "limit"]
        ):
            a = run.arguments()
        with patch.object(run, "resolve", return_value=(Path("mutmut"), "3.8.0")):
            for rows in ([], [("timeout", "case")], [("no-tests", "case")]):
                with patch.object(run, "mutmut", return_value=rows):
                    if not rows:
                        with self.assertRaisesRegex(ValueError, "没有实际"):
                            run.execute(a, {})
                    else:
                        self.assertEqual(run.execute(a, {}), 2)


if __name__ == "__main__":
    unittest.main()
