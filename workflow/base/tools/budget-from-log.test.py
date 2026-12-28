"""python3 budget-from-log.test.py"""
import importlib.util
import json
import re
import unittest
from collections import Counter
from pathlib import Path

spec = importlib.util.spec_from_file_location("budget_from_log", Path(__file__).with_name("budget-from-log.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

BROWSER = "Mozilla/5.0 (Macintosh) Safari/605"


def traefik(ip, second, path="/catalog/1", host="example.com", status=200, agent=None, day=20, **more):
    row = {"ClientHost": "172.70.0.1", "request_Cf-Connecting-Ip": ip, "StartUTC": f"2026-12-{day}T10:{second // 60:02}:{second % 60:02}.123456789Z", "RequestHost": host, "RequestPath": path, "DownstreamStatus": status, **more}
    return json.dumps(row | ({"request_User-Agent": agent} if agent is not None else {}))


def nginx(ip, minute, agent=BROWSER, path="/catalog/1"):
    return f'{ip} - - [20/Dec/2026:10:{minute:02}:00 +0000] "GET {path} HTTP/2.0" 200 512 "-" "{agent}"'


def ask(lines, **options):
    given = {"host": "example.com", "path": re.compile("^/catalog/"), "rows": 24, "size_param": "", "size_max": 100, "free": set()} | options
    return tool.count(lines, **given)


class Budget(unittest.TestCase):
    def test_the_visitor_is_counted_and_not_the_edge(self):
        hours, seen = ask([traefik("8.8.8.8", 1), traefik("8.8.8.8", 70), traefik("9.9.9.9", 5)])
        self.assertEqual({ip: hour.rows for (ip, _), hour in hours.items()}, {"8.8.8.8": 48, "9.9.9.9": 24})
        self.assertEqual(seen, Counter(counted=3))

    def test_what_does_not_count(self):
        lines = [traefik("8.8.8.8", 1, host="other.com"), traefik("8.8.8.8", 1, path="/about"), traefik("8.8.8.8", 1, status=404), traefik("10.0.0.7", 1), traefik("1.1.1.1", 1), "broken", "{also broken"]
        hours, seen = ask(lines, free={"1.1.1.1"})
        self.assertEqual((hours, dict(seen)), ({}, {"refused or missing": 1, "own servers": 2, "unreadable": 1}))
        self.assertEqual(tool.main(["/dev/null", "--path", "x"]), 1)

    def test_a_home_of_ipv6_is_one_visitor(self):
        hours, _ = ask([traefik("2a00:1450:4001:81b::1", 1), traefik("2a00:1450:4001:81b:9::7", 9), traefik("::ffff:8.8.8.8", 1)])
        self.assertEqual(sorted(ip for ip, _ in hours), ["2a00:1450:4001:81b::", "8.8.8.8"])

    def test_a_request_says_how_many_rows_and_never_more_than_the_api_gives(self):
        paths = ["/catalog/?page_size=50", "/catalog/?page_size=9000", "/catalog/?page_size=x", "/catalog/"]
        hours, _ = ask([traefik("8.8.8.8", n, path=path) for n, path in enumerate(paths)], size_param="page_size")
        self.assertEqual(next(iter(hours.values())).rows, 50 + 100 + 24 + 24)

    def test_the_combined_format(self):
        hours, _ = ask([nginx("8.8.8.8", 1), nginx("9.9.9.9", 1, agent="curl/8")])
        self.assertEqual({ip: hour.kind for (ip, _), hour in hours.items()}, {"8.8.8.8": tool.SLOW, "9.9.9.9": tool.PROGRAM})

    def test_the_number_lies_just_above_the_busiest_person(self):
        lines = [traefik("8.8.8.8", second * 9, path=f"/catalog/{second}", agent=BROWSER) for second in range(386)]  # 386 pages, seven a minute
        lines += [traefik("9.9.9.9", second, path=f"/catalog/{second}", agent=BROWSER) for second in range(1200)]  # one each second
        lines += [traefik("4.4.4.4", n, agent="Googlebot/2.1") for n in range(700)]
        lines += [traefik(f"5.5.{n}.1", n, agent=BROWSER) for n in range(200)]
        lines.append(traefik("6.6.6.6", 1, day=27, agent=BROWSER))  # a week later
        hours, seen = ask(lines, rows=1)
        said = tool.report(hours, seen, False)
        self.assertIn("Proposal: 400 rows an hour", said)
        self.assertRegex(said, r"\n400 +2 +0 +.*<- proposal")
        self.assertIn("386 rows, 386 requests", said)
        self.assertIn("more than five times", said)
        self.assertNotRegex(said, r"\d+\.\d+\.\d+\.\d+")
        self.assertIn("8.8.8.8", tool.report(hours, seen, True))

    def test_a_log_without_agents_gives_an_upper_guess(self):
        said = tool.report(*ask([traefik("8.8.8.8", 1), traefik("8.8.8.8", 1, day=27)]), False)
        self.assertIn("keeps no User-Agent", said), self.assertIn("Proposal: 30", said), self.assertIn("An upper guess", said)

    def test_no_proposal_from_what_cannot_show_it(self):
        week = [traefik("6.6.6.6", 1, agent=BROWSER), traefik("6.6.6.6", 1, day=27, agent=BROWSER)]
        capped = [traefik(f"5.5.{n}.1", second * 30, path=f"/catalog/{second}", agent=BROWSER) for n in range(3) for second in range(60)]
        for lines, reason in ((week[:1], "a week is the least"), ([*week, traefik("8.8.8.8", 9, status=429)], "a limit refuses already"), ([*week, *capped], "3 visitors stopped at exactly 60 rows")):
            said = tool.report(*ask(lines, rows=1), False)
            self.assertIn("No proposal: ", said), self.assertIn(reason, said), self.assertNotIn("<- proposal", said), self.assertIn("what a number would do", said)

    def test_round_numbers(self):
        self.assertEqual([tool.above(n) for n in (0, 1, 9, 24, 386, 400, 1251)], [1, 2, 10, 30, 400, 500, 1500])


if __name__ == "__main__":
    unittest.main()
