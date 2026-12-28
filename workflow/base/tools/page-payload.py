#!/usr/bin/env python3
"""What a Next.js page sends and does not show: page-payload.py URL... [--json] [--fail-kb N]

A page carries its data a second time, for the browser (`__NEXT_DATA__`, the Flight chunks `self.__next_f`). Whoever copies a site reads that and needs no
API: a whole API answer handed to a client component is public, with the fields that nobody sees.

For each list of records in there: how many, how big, and which fields never appear in the page's text or attributes. A field behind a tab or a click counts
as not shown, so a person judges. Names of fields only, never a value. It reads the page once, as anybody does. Exit code 1 with `--fail-kb` when a list
sends more than so many KB in fields that are not shown, 2 when a page could not be read.
"""

from __future__ import annotations

import argparse
import html
import json
import re
import sys
import urllib.parse
import urllib.request
from collections import defaultdict
from html.parser import HTMLParser
from typing import Any, Iterator

LIMIT = 20 * 1024 * 1024
RECORDS = 3  # a list of fewer is no bulk
#: Names that deserve a look wherever they stand, shown or not.
PRIVATE = re.compile(r"(?i)(e-?mail|phone|passw|secret|token|api_?key|address|birth|iban|cost|margin|supplier|internal|^notes?$|owner)")
_PUSH = re.compile(r"self\.__next_f\.push\((\[.*\])\)\s*;?\s*$", re.S)


class Page(HTMLParser):
    """The words and attributes of the page, and its scripts apart."""

    def __init__(self, source: str):
        super().__init__(convert_charrefs=True)
        self.words: list[str] = []
        self.scripts: list[tuple[dict, str]] = []
        self._script: dict | None = None
        self.feed(source)

    def handle_starttag(self, tag: str, attrs: list) -> None:
        if tag in ("script", "style"):
            self._script = {"tag": tag, **dict(attrs)}
        else:
            self.words += [value for _, value in attrs if value]

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style"):
            self._script = None

    def handle_data(self, data: str) -> None:
        if self._script is None:
            self.words.append(data)
        elif self._script["tag"] == "script":
            self.scripts.append((self._script, data))


def flight(chunks: str) -> Iterator[Any]:
    """The rows of React's wire format that hold JSON. `T` rows are long texts with their length in bytes; the rest is code to load."""
    data, at = chunks.encode(), 0
    while at < len(data):
        head = re.compile(rb"([0-9a-f]*):").match(data, at)
        if not head:
            at = data.find(b"\n", at) + 1 or len(data)
            continue
        at = head.end()
        if text := re.compile(rb"T([0-9a-f]+),").match(data, at):
            end = text.end() + int(text[1], 16)
            yield data[text.end():end].decode(errors="replace")
            at = end
            continue
        end = data.find(b"\n", at)
        end = len(data) if end < 0 else end
        row, at = data[at:end], end + 1
        if row[:1] in b'[{"':
            try:
                yield json.loads(row)
            except ValueError:
                pass


def payloads(page: Page) -> list[tuple[str, int, list[Any]]]:
    """Where the data stands, its size in bytes and its JSON."""
    found, pushed = [], []
    for attrs, source in page.scripts:
        if attrs.get("id") == "__NEXT_DATA__":
            found.append(("__NEXT_DATA__", len(source.encode()), [json.loads(source)]))
        elif match := _PUSH.search(source.strip()):
            try:
                part = json.loads(match[1])
            except ValueError:
                continue
            if len(part) > 1 and part[0] == 1 and isinstance(part[1], str):
                pushed.append(part[1])
    if pushed:
        whole = "".join(pushed)
        found.append(("Flight", len(whole.encode()), list(flight(whole))))
    return found


def lists(value: Any, path: str = "") -> Iterator[tuple[str, list[dict]]]:
    """Lists of plain records, the outer ones first. A React element is a list that begins with "$": markup, looked through."""
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from lists(inner, path if key in ("children", "props", "pageProps") else f"{path}.{key}".strip("."))
    elif isinstance(value, list):
        records = [item for item in value if isinstance(item, dict)]
        if len(records) >= RECORDS and len(records) == len(value):
            yield path or "(no name)", records
        else:
            for item in value[3:4] if value[:1] == ["$"] else value:
                yield from lists(item, path)


def leaves(record: Any, path: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(record, dict):
        for key, inner in record.items():
            yield from leaves(inner, f"{path}.{key}".strip("."))
    elif isinstance(record, list):
        for item in record:
            yield from leaves(item, f"{path}[]")
    else:
        yield path, record


def plain(text: str) -> str:
    return " ".join(html.unescape(urllib.parse.unquote(text)).casefold().split())


class Shown:
    def __init__(self, page: Page):
        self.text = plain(" \n ".join(page.words))
        #: 12 500, 12,500 and 12.500 are one number.
        self.numbers = {re.sub(r"\D", "", found) for found in re.findall(r"\d{1,3}(?:[ .,'’]\d{3})+(?!\d)|\d+", self.text)}

    def has(self, value: Any) -> bool | None:
        """None: the value says nothing (empty, a flag, one letter, a reference inside the wire format)."""
        if value is None or isinstance(value, bool):
            return None
        if isinstance(value, (int, float)):
            digits = re.sub(r"\D", "", str(abs(value)))
            return None if len(digits) < 3 else digits in self.numbers or str(int(abs(value))) in self.numbers
        text = plain(value)
        if len(text) < 3 or value.startswith("$"):
            return None
        digits = re.sub(r"\D", "", text)
        return text in self.text or (len(digits) >= 3 and digits in self.numbers and not re.search(r"[^\W\d]", text))


def report(name: str, records: list[dict], shown: Shown) -> dict:
    size: dict[str, int] = defaultdict(int)
    seen: dict[str, list[bool]] = defaultdict(list)
    for record in records:
        for path, value in leaves(record):
            size[path] += len(json.dumps(value, ensure_ascii=False).encode()) + len(path.rsplit(".", 1)[-1]) + 4
            if (answer := shown.has(value)) is not None:
                seen[path].append(answer)
    hidden = sorted((path for path, answers in seen.items() if not any(answers)), key=lambda path: -size[path])
    return {"list": name, "records": len(records), "kb": round(sum(size.values()) / 1024, 1), "fields": len(size), "hidden": hidden,
            "hidden_kb": round(sum(size[path] for path in hidden) / 1024, 1), "look": sorted(path for path in size if PRIVATE.search(path.rsplit(".", 1)[-1].strip("[]")))}


def audit(source: str) -> dict:
    page = Page(source)
    shown, found = Shown(page), {}
    parts = payloads(page)
    for _, _, values in parts:
        for value in values:
            for name, records in lists(value):
                one = report(name, records, shown)
                key = (name, len(records), tuple(sorted({k for r in records for k in r})))
                found.setdefault(key, {**one, "times": 0})["times"] += 1
    return {"html_kb": round(len(source.encode()) / 1024, 1), "data_kb": {name: round(size / 1024, 1) for name, size, _ in parts},
            "lists": sorted(found.values(), key=lambda one: -one["hidden_kb"])}


def read(url: str) -> str:
    if urllib.parse.urlsplit(url).scheme not in ("http", "https"):
        raise ValueError("an http(s) address")
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; page-payload)", "Accept": "text/html"})
    with urllib.request.urlopen(request, timeout=30) as answer:  # noqa: S310 - the scheme is checked
        return answer.read(LIMIT).decode(answer.headers.get_content_charset() or "utf-8", "replace")


def words(url: str, said: dict) -> str:
    data = ", ".join(f"{name} {kb} KB" for name, kb in said["data_kb"].items()) or "no Next.js data"
    out = [f"{url}: HTML {said['html_kb']} KB, of it {data}"]
    for one in said["lists"]:
        out.append(f"  {one['list']}: {one['records']} records, {one['fields']} fields, {one['kb']} KB{', sent ' + str(one['times']) + ' times' if one['times'] > 1 else ''}")
        if one["hidden"]:
            more = f" and {len(one['hidden']) - 15} more" if len(one["hidden"]) > 15 else ""
            out.append(f"    not on the page ({one['hidden_kb']} KB): {', '.join(one['hidden'][:15])}{more}")
        if one["look"]:
            out.append(f"    look at: {', '.join(one['look'][:15])}")
    return "\n".join(out)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("urls", nargs="+")
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--fail-kb", type=float)
    args = parser.parse_args(argv)
    code, all_said = 0, {}
    for url in args.urls:
        try:
            all_said[url] = audit(read(url))
        except (OSError, ValueError) as exc:
            all_said[url], code = {"error": f"{type(exc).__name__}: {exc}"}, 2
            continue
        if args.fail_kb is not None and any(one["hidden_kb"] > args.fail_kb for one in all_said[url]["lists"]):
            code = max(code, 1)
    if args.json:
        print(json.dumps(all_said, indent=1))
    else:
        print("\n\n".join(f"{url}: {said['error']}" if "error" in said else words(url, said) for url, said in all_said.items()))
    return code


if __name__ == "__main__":
    sys.exit(main())
