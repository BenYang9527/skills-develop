import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from npath import scan


class TestNPath(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.source = Path(tmp.name, "sample.py")

    def scores(self, text, all_functions=True):
        self.source.write_text(text, encoding="utf-8")
        return [r["value"] for r in scan([self.source], all_functions)["npath"]]

    def test_boundary_and_exits(self):
        branch = "    if x: x += 1\n"
        text = (
            "def edge(x):\n"
            + branch * 5
            + "def over(x):\n"
            + branch * 6
            + "def guards(x):\n"
            + "    if x: return\n" * 6
            + "def big(x):\n"
            + branch * 54
        )
        self.assertEqual(self.scores(text), ["32", "64", "7", str(2**54)])
        self.assertEqual(self.scores(text, False), ["64", str(2**54)])

    def test_inline_arguments_and_nested_functions(self):
        args = ",".join("1 if x else 0" for _ in range(6))
        text = f"def outer(x):\n    def inner(): return f({args})\n    return inner\n"
        self.assertEqual(self.scores(text), ["1", "64"])
        self.assertEqual(
            self.scores(f"def check(x):\n    if f({args}): return 1\n"), ["128"]
        )

    def test_context_arguments_preserve_inline_decisions(self):
        args = ",".join(f"1 if b[{i}] else 0" for i in range(6))
        program = f"""
def expanded(b):
    manager = f({args})
    with manager: pass
def inline(b):
    with f({args}): pass
async def split(b):
    async with f({args}) as item, g(1 if item else 0): pass
"""
        self.assertEqual(self.scores(program, False), ["64", "64", "128"])

    def test_chained_comparisons_as_values_and_conditions(self):
        args = ",".join(f"0 < b[{i}] < 2" for i in range(6))
        program = f"""
def chained(b): return f({args})
def guard(x):
    if 0 < x < 2: return 1
    return 2
def value(x, y): return 0 < x < (1 if y else 2)
"""
        self.assertEqual(self.scores(program), ["64", "3", "3"])
        self.assertEqual(self.scores(program, False), ["64"])

    def test_short_circuit_and_loops(self):
        self.assertEqual(
            self.scores("""
async def f(xs):
    for x in xs:
        if x: return 1
    if xs: return 2
def g(x, y):
    if x and y: return 1
    return 2
"""),
            ["4", "3"],
        )

    def test_failures_are_not_empty_reports(self):
        self.source.write_text("def f(): return 1\n", encoding="utf-8")
        bad = self.source.with_name("bad.py")
        for code, files in [
            ("", []),
            ("x=1", [bad]),
            ("def bad(", [self.source, bad]),
            ("def f():\n    try: pass\n    except* ValueError: pass\n", [bad]),
        ]:
            bad.write_text(code, encoding="utf-8")
            result = subprocess.run(
                [sys.executable, Path(__file__).with_name("npath.py"), *files],
                capture_output=True,
                check=False,
            )
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)
