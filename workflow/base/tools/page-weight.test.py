"""page-weight: the sum, the chain of imports and the exit codes, on an export written by hand."""
import importlib.util
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("page_weight", Path(__file__).with_name("page-weight.py"))
page_weight = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(page_weight)

CHART = "[project]/node_modules/.pnpm/chart@1/node_modules/chart/index.js [app-client] (ecmascript)"
COLOR = "[project]/node_modules/.pnpm/color@1/node_modules/color/index.js [app-client] (ecmascript)"
SHELL = "[project]/packages/ui/src/index.ts [app-client] (ecmascript)"
ROWS = [
    {"type": "route", "route": "/[locale]/contact"},
    {"type": "group", "route": "/[locale]/contact", "kind": "bootstrap", "outputs": ["a.js", {"filename": "b.js"}]},
    {"type": "group", "route": "/[locale]/contact", "kind": "async", "outputs": ["later.js"]},
    {"type": "part", "route": "/[locale]/contact", "filename": "a.js", "source_path": "[project]/packages/ui/src/index.ts", "compressed_size": 1024},
    {"type": "part", "route": "/[locale]/contact", "filename": "b.js", "source_path": "[project]/node_modules/.pnpm/chart@1/node_modules/chart/index.js", "compressed_size": 4096},
    {"type": "part", "route": "/[locale]/contact", "filename": "later.js", "source_path": "[project]/node_modules/.pnpm/map@1/node_modules/map/index.js", "compressed_size": 9000},
    {"type": "part", "route": "/other", "filename": "a.js", "source_path": "[project]/packages/ui/src/index.ts", "compressed_size": 7000},
    {"type": "module", "ident": SHELL, "dependencies": {"sync": [CHART]}},
    {"type": "module", "ident": CHART, "dependencies": {"sync": [COLOR]}},
    {"type": "module", "ident": COLOR, "dependencies": {}},
]


def run(*args):
    with tempfile.NamedTemporaryFile("w", suffix=".jsonl") as file:
        file.write("\n".join(json.dumps(row) for row in ROWS))
        file.flush()
        out = io.StringIO()
        with redirect_stdout(out), redirect_stderr(out):
            code = page_weight.main([file.name, *args])
    return code, out.getvalue()


class PageWeight(unittest.TestCase):
    def test_counts_what_comes_with_the_page_and_not_what_comes_later(self):
        code, said = run("/[locale]/contact")
        self.assertEqual(code, 0)
        self.assertIn("5 KB compressed", said)
        self.assertIn("4 KB  chart", said)
        self.assertNotIn("map", said)

    def test_names_the_file_of_ours_that_brings_a_package_in(self):
        _, said = run("/[locale]/contact", "color@1", "nowhere")
        self.assertRegex(said, r"brought in by\n\s+packages/ui/src/index\.ts\n\s+chart/index\.js\n\s+color/index\.js")
        self.assertIn("nowhere: not in the browser's code", said)

    def test_a_budget_and_a_page_that_is_not_there(self):
        self.assertEqual(run("/[locale]/contact", "--fail-kb", "4")[0], 1)
        self.assertEqual(run("/[locale]/contact", "--fail-kb", "5")[0], 0)
        code, said = run("/nothing")
        self.assertEqual(code, 2)
        self.assertIn("/[locale]/contact", said)


if __name__ == "__main__":
    unittest.main()
