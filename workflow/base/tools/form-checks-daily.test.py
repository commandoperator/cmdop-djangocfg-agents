"""python3 form-checks-daily.test.py. The site's server and the browser are stand-ins; what is tested is who may say what to whom."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).with_name("form-checks-daily.py")

SERVER = '''import json, os, sys
log, state, action, name, *rest = sys.argv[1], sys.argv[2], *sys.argv[4:]
body = sys.stdin.buffer.read() if action == "sign" else b""
open(log, "a").write(" ".join([action, name, *rest, body.decode()]).strip() + "\\n")
if state == "silent": sys.exit("no such container")
if action == "begin": print(json.dumps({"run": "r1", "state": "red" if state == "deaf" else "open", "reason": "it does not read the mark", "page": "https://example.com/", "url": "https://example.com/api/"}))
if action == "sign": print(json.dumps({"X-Form-Check": "for " + body.decode()}))
if action == "end" and state == "slow":
    import time; time.sleep(2); open(log, "a").write("ended " + name + "\\n")
if action == "end": print("a line of a log"); print(json.dumps({"state": "red" if rest else "green", "reason": rest[0] if rest else ""}))
'''
BROWSER = '''import base64, json, sys, time
mode, log = sys.argv[1:3]
if mode == "broken": sys.exit("Cannot read package config")
print('{"ready":true}', flush=True)
task = json.loads(sys.stdin.readline())
open(log, "a").write("task " + ",".join(sorted(task)) + "\\n")
def sign(body):
    print(json.dumps({"sign": base64.b64encode(body).decode()}), flush=True)
    return json.loads(sys.stdin.readline())
if task.get("look"):
    if mode == "old": sign(b"{}")
    print(json.dumps({"problem": "no such button" if mode == "button" else ""}), flush=True); sys.exit()
if mode == "dies": sys.exit("Executable doesn't exist")
if mode == "greedy": problem = "; ".join(sorted({str(sign(b"x")) for _ in range(9)}))
elif mode == "button": problem = "the button is not there"
else: problem = "" if sign(b"{}")["headers"] == {"X-Form-Check": "for {}"} else "wrong signature"
print(json.dumps({"problem": problem}), flush=True)
'''


class Daily(unittest.TestCase):
    def run_tool(self, *sites, browser="fine", more=(), page=None):
        """Each site is a name and how its server behaves."""
        folder = Path(tempfile.mkdtemp())
        (folder / "server.py").write_text(SERVER), (folder / "browser.py").write_text(BROWSER)
        log = folder / "log"
        (folder / "sites.json").write_text(json.dumps({
            "browser": [sys.executable, str(folder / "browser.py"), browser, str(log)],
            "sites": [{"name": name, "server": [sys.executable, str(folder / "server.py"), str(log), state], "form": "contact", "steps": [{"click": "Send"}], **({"page": page} if page else {})} for name, state in sites]}))
        done = subprocess.run([sys.executable, str(TOOL), str(folder / "sites.json"), *more], capture_output=True, text=True, timeout=60)
        return done.returncode, done.stdout, log.read_text()

    def test_green_and_the_browser_learns_nothing_but_its_task(self):
        code, out, log = self.run_tool(("one", "fine"))
        self.assertEqual((code, out), (0, "one contact (page): GREEN\n"))
        self.assertEqual(log.splitlines(), ["begin contact", "task page,steps,url", "sign r1 {}", "end r1"])

    def test_a_red_form_is_the_news_of_its_site_and_not_a_broken_job(self):
        code, out, log = self.run_tool(("one", "fine"), browser="button")
        self.assertEqual(code, 0)
        self.assertIn("RED", out), self.assertIn("end r1 --problem=the button is not there", log)

    def test_an_endpoint_that_does_not_read_the_mark_gets_no_browser(self):
        code, out, log = self.run_tool(("one", "deaf"))
        self.assertEqual((code, log), (0, "begin contact\n"))
        self.assertIn("RED | it does not read the mark", out)

    def test_a_site_that_is_silent_does_not_stop_the_next(self):
        code, out, _ = self.run_tool(("one", "silent"), ("two", "fine"))
        self.assertEqual(code, 1)
        self.assertIn("one contact (page): NOT CHECKED | the server did not answer: no such container", out), self.assertIn("two contact (page): GREEN", out)

    def test_a_browser_that_does_not_start_makes_no_form_red(self):
        with self.assertRaises(FileNotFoundError):  # no site was asked for anything
            self.run_tool(("one", "fine"), browser="broken")

    def test_a_browser_that_dies_is_a_broken_job_and_closes_the_run(self):
        code, out, log = self.run_tool(("one", "fine"), browser="dies")
        self.assertEqual(code, 1)
        self.assertIn("end r1 --problem=the browser did not finish: Executable doesn't exist", log)

    def test_the_next_site_does_not_wait_for_the_ways_of_the_last(self):
        code, out, log = self.run_tool(("one", "slow"), ("two", "fine"))
        self.assertEqual((code, out.splitlines()), (0, ["one contact (page): GREEN", "two contact (page): GREEN"]))
        self.assertLess(log.rindex("begin contact"), log.index("ended r1"))

    def test_a_look_asks_no_server(self):
        code, out, log = self.run_tool(("one", "fine"), ("two", "fine"), more=["--look"], page="https://example.com/contact")
        self.assertEqual((code, log), (0, "task look,page,seconds,steps\n" * 2))
        self.assertEqual(out.splitlines()[0], "one contact (page): every step is there; nothing was sent")
        code, out, log = self.run_tool(("one", "fine"), more=["--look"], page="https://example.com/contact", browser="button")
        self.assertEqual(code, 1), self.assertIn("A STEP IS MISSING | no such button", out), self.assertNotIn("begin", log)

    def test_a_browser_that_does_not_know_a_look_gets_no_signature(self):
        code, out, log = self.run_tool(("one", "fine"), more=["--look"], page="https://example.com/contact", browser="old")
        self.assertEqual(code, 1), self.assertIn("older than this script", out), self.assertNotIn("sign", log)

    def test_a_list_that_does_not_fit_is_refused(self):
        with self.assertRaises(FileNotFoundError):  # nobody was asked
            self.run_tool(*[(f"site{n}", "fine") for n in range(21)])

    def test_the_browser_gets_three_signatures_and_no_more(self):
        _, out, log = self.run_tool(("one", "fine"), browser="greedy")
        self.assertEqual(log.count("sign r1"), 3)
        self.assertIn("no more signatures", out)


if __name__ == "__main__":
    unittest.main()
