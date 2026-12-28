#!/usr/bin/env python3
"""Which number for `drf_anonymous_rows_per_hour`, or for a budget of pages, read out of the site's own access log.

    budget-from-log.py access.log access.log.1 access.log.2.gz --host example.com --path '^/catalog/[^/?]+' --rows 24
    budget-from-log.py access.log --host api.example.com --path '^/api/items/' --rows 50 --size-param page_size

The log is JSON lines (Traefik) or the combined format (nginx, Apache). It counts as the budget does: by address and clock hour, an IPv6 home as one /64, private
addresses and `--free` ones left out. A log knows requests and not rows: `--rows` is what one of them gives, `--size-param` the query parameter that asks for more.

It prints what each number would do, and proposes one just above the busiest slow visitor. Three times as much stops almost nobody. `Slow` is not `human`: a log
cannot tell a person from a patient program, and copiers with many addresses are all slow. The busiest ones are described, so that somebody judges; addresses
stand there only with `--addresses`.

No proposal from less than a week: a single day shows far less than honest visitors take in a full one. Nor from a log in which a limit already
refuses, because it cannot show what people would have read without it. Reads only, line by line; whole log or nothing: a line it
cannot read is counted and told.

What no number does: most copying comes from very many addresses that take one page each.
"""

from __future__ import annotations

import argparse
import gzip
import ipaddress
import json
import re
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from datetime import datetime, timezone
from typing import NamedTuple, Optional
from urllib.parse import parse_qs, urlsplit

COMBINED = re.compile(r'(?P<ip>\S+) \S+ \S+ \[(?P<at>[^\]]+)\] "(?P<method>[A-Z]+) (?P<path>\S+)[^"]*" (?P<status>\d{3}) \S+(?: "[^"]*" "(?P<agent>[^"]*)")?')
ROBOT = re.compile(r"bot|crawl|spider|slurp|facebookexternalhit|preview|monitor|uptime|lighthouse|headless|python|curl|wget|go-http|java/|okhttp|axios|node|scrapy|libwww|httpx|^-?$", re.I)
VISITOR = ("request_Cf-Connecting-Ip", "request_X-Real-Ip", "ClientHost", "remote_addr", "client_ip")
QUICK = 20  # so many in one minute is no person who reads
SLOW, QUICKLY, PROGRAM = "slow, people and others", "too quick for a person", "says that it is a program"
WEEK = 7 * 24
STEPS = (1, 1.5, 2, 3, 4, 5, 6, 8)


class Hit(NamedTuple):
    ip: str
    at: datetime
    host: str
    path: str
    status: int
    agent: Optional[str]  # None: the log does not keep it


def parse(line: str) -> Optional[Hit]:
    if line.startswith("{"):
        try:
            row = json.loads(line)
            at = datetime.fromisoformat(re.sub(r"(\.\d{6})\d*", r"\1", str(row.get("StartUTC") or row.get("time") or row["time_iso8601"])).replace("Z", "+00:00"))
            agent = row.get("request_User-Agent", row.get("http_user_agent"))
            ip = next(row[name] for name in VISITOR if row.get(name) and row[name] != "-")
            return Hit(ip, at if at.tzinfo else at.replace(tzinfo=timezone.utc), str(row.get("RequestHost") or row.get("host") or "").split(":")[0].lower(), str(row.get("RequestPath") or row.get("request_uri") or ""),
                       int(row.get("DownstreamStatus") or row.get("status") or 0), agent)
        except (ValueError, KeyError, StopIteration, TypeError):
            return None
    if found := COMBINED.match(line):
        try:
            return Hit(found["ip"], datetime.strptime(found["at"], "%d/%b/%Y:%H:%M:%S %z"), "", found["path"], int(found["status"]), found["agent"])
        except ValueError:
            return None
    return None


def who(text: str, free: set[str]) -> Optional[str]:
    """As `django_cfg.middleware.row_budget.visitor_key`: None for our own servers."""
    try:
        ip = ipaddress.ip_address(text.strip("[]"))
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:
        ip = ip.ipv4_mapped
    if not ip.is_global or str(ip) in free:
        return None
    return str(ip) if ip.version == 4 else str(ipaddress.ip_network((ip, 64), strict=False).network_address)


class Hour:
    """One visitor in one clock hour."""

    __slots__ = ("agent", "minutes", "paths", "requests", "rows")

    def __init__(self) -> None:
        self.rows = self.requests = 0
        self.minutes: Counter[int] = Counter()
        self.paths: set[int] = set()
        self.agent: Optional[str] = None

    @property
    def quick(self) -> bool:
        return max(self.minutes.values()) >= QUICK

    @property
    def kind(self) -> str:
        if self.agent is not None and ROBOT.search(self.agent):
            return PROGRAM
        return QUICKLY if self.quick else SLOW


def count(lines: Iterable[str], *, host: str, path: re.Pattern[str], rows: int, size_param: str, size_max: int, free: set[str]) -> tuple[dict[tuple[str, int], Hour], Counter]:
    hours: dict[tuple[str, int], Hour] = defaultdict(Hour)
    seen: Counter = Counter()
    for line in lines:
        # Cheap first: most lines of a shared gateway are of other sites.
        if host and line.startswith("{") and host not in line:
            continue
        hit = parse(line)
        if hit is None:
            seen["unreadable"] += bool(line.strip())
            continue
        if (host and hit.host and hit.host != host) or not path.search(hit.path):
            continue
        if hit.status == 429:
            seen["already refused by a limit (429)"] += 1
            continue
        if not 200 <= hit.status < 400:
            seen["refused or missing"] += 1
            continue
        if (visitor := who(hit.ip, free)) is None:
            seen["own servers"] += 1
            continue
        asked = parse_qs(urlsplit(hit.path).query).get(size_param, [""])[0] if size_param else ""
        got = min(int(asked), size_max) if asked.isdigit() and int(asked) else rows
        hour = hours[visitor, int(hit.at.timestamp()) // 3600]
        hour.rows += got
        hour.requests += 1
        hour.minutes[int(hit.at.timestamp()) // 60] += 1
        hour.paths.add(hash(hit.path))
        if hit.agent is not None:
            hour.agent = hit.agent
        seen["counted"] += 1
    return dict(hours), seen


def above(number: int) -> int:
    """The next round number: 386 -> 400, 401 -> 500."""
    power = 1
    while True:
        for step in STEPS:
            if (candidate := int(step * power)) > number and candidate == step * power:
                return candidate
        power *= 10


def at(values: list[int], share: float) -> int:
    return values[min(len(values) - 1, int(len(values) * share))] if values else 0


def report(hours: dict[tuple[str, int], Hour], seen: Counter, addresses: bool) -> str:
    out = []
    if not hours:
        return "Nothing to count: is --host the name in the log, and does --path match with the leading slash?\n" + ", ".join(f"{name}: {n}" for name, n in seen.items())
    all_rows = sum(hour.rows for hour in hours.values())
    first, last = min(h for _, h in hours), max(h for _, h in hours)
    out.append(f"{seen['counted']} requests, {all_rows} rows, {len({v for v, _ in hours})} addresses, {last - first + 1} hours. Left out: " + (", ".join(f"{n} {name}" for name, n in seen.items() if name != "counted") or "nothing"))
    if all(hour.agent is None for hour in hours.values()):
        out.append("This log keeps no User-Agent: a program that names itself, a search engine among them, counts as a visitor here. Every number below is an upper guess.")
    out.append("\nrows in an hour           hours   median    99 %   99.9 %     most")
    kinds: dict[str, list[int]] = defaultdict(list)
    for hour in hours.values():
        kinds[hour.kind].append(hour.rows)
    for kind in (SLOW, QUICKLY, PROGRAM):
        if values := sorted(kinds.get(kind, [])):
            out.append(f"{kind:<25}{len(values):>6}{at(values, .5):>9}{at(values, .99):>8}{at(values, .999):>9}{values[-1]:>9}")

    people = max(kinds.get(SLOW, [0]))
    most = max(hour.rows for hour in hours.values())
    alike = sum(hour.rows == most for hour in hours.values())
    why_not = [reason for reason in (
        f"the log holds {last - first + 1} hours, and a week is the least: a busy day may be missing" if last - first + 1 < WEEK - 1 else "",
        "a limit refuses already, so the log cannot show what people would have read" if seen["already refused by a limit (429)"] else "",
        f"{alike} visitors stopped at exactly {most} rows: it looks as if a limit were on" if alike >= 3 and most >= 50 else "",
    ) if reason]
    proposal = None if why_not else above(people)
    out.append("\nwhat a number would do    addresses refused      of them only slow ones   rows kept back")
    for number in sorted({above(n) for n in (people // 8, people // 4, people // 2, people, people * 2, people * 4)}):
        over = [(visitor, hour) for (visitor, _), hour in hours.items() if hour.rows > number]
        back = sum(hour.rows - number for _, hour in over)
        out.append(f"{number:<26}{len({v for v, _ in over}):>17}{len({v for v, hour in over if hour.kind == SLOW}):>29}{100 * back / all_rows:>14.1f} %{'   <- proposal' if number == proposal else ''}")

    out.append("\nthe busiest slow ones; a patient program is among them more often than not")
    for (visitor, clock), hour in sorted(((k, h) for k, h in hours.items() if h.kind == SLOW), key=lambda one: -one[1].rows)[:5]:
        when = datetime.fromtimestamp(clock * 3600, timezone.utc).strftime("%d %b %H:00")
        out.append(f"  {hour.rows} rows, {hour.requests} requests in {len(hour.minutes)} different minutes, {100 * len(hour.paths) // hour.requests} % different pages, at most {max(hour.minutes.values())} a minute, {when} UTC{f', {visitor}' if addresses else ''}")
    usual = at(sorted(kinds.get(SLOW, [0])), .99)
    if people > 5 * max(usual, 1):
        out.append(f"  The busiest took more than five times what 99 % take ({usual}): an office behind one address, or a patient program. Without it the number would be lower.")
    if why_not:
        out.append("\nNo proposal: " + "; ".join(why_not) + ".")
        return "\n".join(out)
    guess = "An upper guess, without a User-Agent. " if all(hour.agent is None for hour in hours.values()) else ""
    out.append(f"\nProposal: {proposal} rows an hour. Watch first (drf_anonymous_rows_watch_only=True), then switch on. {guess}It stops one greedy machine, not a copier with many addresses.")
    return "\n".join(out)


def lines_of(paths: list[str]) -> Iterator[str]:
    for path in paths:
        if path == "-":
            yield from sys.stdin
            continue
        with (gzip.open(path, "rt", errors="replace") if path.endswith(".gz") else open(path, errors="replace")) as stream:
            yield from stream


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("logs", nargs="+", help="files, .gz too, or - for stdin")
    parser.add_argument("--host", default="", help="the site's name in a log of many sites")
    parser.add_argument("--path", required=True, help="regular expression for the address of a list or a page, with its leading slash")
    parser.add_argument("--rows", type=int, default=1, help="rows that one request gives; 1 counts pages")
    parser.add_argument("--size-param", default="", help="query parameter for the size of a page")
    parser.add_argument("--size-max", type=int, default=100, help="the most that the API gives at once")
    parser.add_argument("--free", action="append", default=[], help="an address of your own servers or monitors")
    parser.add_argument("--addresses", action="store_true", help="print the busiest addresses too: they are people's data")
    args = parser.parse_args(argv)
    hours, seen = count(lines_of(args.logs), host=args.host.lower(), path=re.compile(args.path), rows=args.rows, size_param=args.size_param, size_max=args.size_max, free=set(args.free))
    print(report(hours, seen, args.addresses))
    return 0 if hours else 1


if __name__ == "__main__":
    sys.exit(main())
