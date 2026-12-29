"""page-headers: what counts as missing (no network)."""
import contextlib
import importlib.util
import io
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("page_headers", Path(__file__).with_name("page-headers.py"))
ph = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ph)

GOOD = {"x-content-type-options": "nosniff", "referrer-policy": "strict-origin-when-cross-origin", "x-frame-options": "DENY",
        "strict-transport-security": "max-age=31536000", "content-security-policy": "default-src 'self'; frame-ancestors 'none'"}


def run(headers, *args, url="https://example.com/"):
    def read(asked, timeout):
        if isinstance(headers, Exception):
            raise headers
        return asked, headers

    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = ph.main([url, *args], read=read)
    return code, out.getvalue()


class PageHeadersTests(unittest.TestCase):
    def test_a_page_with_all_of_them_passes_without_a_note(self):
        self.assertEqual(run(GOOD), (0, "✓ https://example.com/\n"))

    def test_each_missing_one_is_named(self):
        code, out = run({})
        self.assertEqual(code, 1)
        for name in ("nosniff", "Referrer-Policy", "X-Frame-Options", "Strict-Transport-Security"):
            self.assertIn(name, out)
        self.assertIn("note: no Content-Security-Policy", out)

    def test_a_watched_policy_frames_nothing_and_is_a_note(self):
        rest = {k: v for k, v in GOOD.items() if k not in ("content-security-policy", "x-frame-options")}
        code, out = run({**rest, "content-security-policy-report-only": GOOD["content-security-policy"]})
        self.assertEqual(code, 1)
        self.assertIn("missing X-Frame-Options", out)
        self.assertIn("only watched", out)
        self.assertEqual(run({**rest, "content-security-policy": "frame-ancestors 'self' https://app.example.com"})[0], 0)

    def test_meant_to_be_framed_http_and_a_switched_off_hsts(self):
        self.assertEqual(run({k: v for k, v in GOOD.items() if k not in ("x-frame-options", "content-security-policy")}, "--frames")[0], 0)
        bare = {k: v for k, v in GOOD.items() if k != "strict-transport-security"}
        self.assertEqual(run(bare, url="http://example.com/")[0], 0)
        self.assertEqual(run({**bare, "strict-transport-security": "max-age=0"})[0], 1)

    def test_a_page_that_cannot_be_read_is_not_a_pass(self):
        code, out = run(TimeoutError())
        self.assertEqual((code, "not read" in out), (2, True))


if __name__ == "__main__":
    unittest.main()
