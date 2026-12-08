"""wait-routed: gap vs application answers, consecutive passes, deadline (no network)."""
import contextlib
import importlib.util
import io
import json
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("wait_routed", Path(__file__).with_name("wait-routed.py"))
wr = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(wr)

EDGE = (404, "text/plain; charset=utf-8", b"404 page not found\n", None)
OK = (200, "application/json", b"{}", None)
REFUSED = (None, "", b"", "ConnectionRefusedError: x")


class Clock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    def sleep(self, s):
        self.t += s


def run(answers, *args):
    seq = iter(answers)
    clock = Clock()
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = wr.main(["http://x/", *args], probe_fn=lambda u, t: next(seq), clock=clock.now, sleep=clock.sleep)
    return code, json.loads(out.getvalue())


class WaitRoutedTests(unittest.TestCase):
    def test_edge_404_and_gateway_errors_are_waited_out(self):
        code, rep = run([REFUSED, EDGE, (502, "text/html", b"", None), OK, OK, OK])
        self.assertEqual(code, 0)
        self.assertEqual(rep["result"], "routed")
        self.assertEqual([s["verdict"] for s in rep["samples"]], ["gap", "gap", "gap", "pass", "pass", "pass"])

    def test_application_404_fails_fast(self):
        code, rep = run([EDGE, (404, "text/html", b"<!doctype html>", None)])
        self.assertEqual(code, 1)
        self.assertEqual(len(rep["samples"]), 2)

    def test_application_500_fails_fast(self):
        code, _ = run([(500, "text/html", b"oops", None)])
        self.assertEqual(code, 1)

    def test_passes_must_be_consecutive(self):
        code, rep = run([OK, OK, EDGE, OK, OK, OK])
        self.assertEqual(code, 0)
        self.assertEqual(len(rep["samples"]), 6)

    def test_deadline(self):
        code, rep = run([EDGE] * 100, "--deadline", "5", "--interval", "1")
        self.assertEqual(code, 2)
        self.assertEqual(rep["result"], "deadline")

    def test_expect_narrows_accepted_statuses(self):
        code, _ = run([(302, "text/html", b"", None)], "--expect", "200")
        self.assertEqual(code, 1)
        code, _ = run([(302, "text/html", b"", None)] * 3, "--expect", "200,302")
        self.assertEqual(code, 0)

    def test_redirect_is_an_answer_by_default(self):
        code, _ = run([(302, "text/html", b"", None)] * 3)
        self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
