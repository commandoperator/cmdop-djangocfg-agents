"""python3 page-payload.test.py"""
import importlib.util
import json
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("page_payload", Path(__file__).with_name("page-payload.py"))
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)

CARS = [{"id": 90000 + n, "title": f"Sedan number {n}", "price": 12500 + n, "vin": f"VIN{n:014}", "dealer": {"email": f"d{n}@example.com"}, "sold": False} for n in range(5)]
BODY = "".join(f'<a href="/cars/{c["id"]}"><b>{c["title"]}</b> {c["price"]:,} USD</a>' for c in CARS)


def push(text):
    return f"<script>self.__next_f.push({json.dumps([1, text])})</script>"


def flight_page(*rows, body=BODY, cut=40):
    whole = "\n".join(rows) + "\n"
    return f"<html><body>{body}{''.join(push(whole[n:n + cut]) for n in range(0, len(whole), cut))}</body></html>"


class Payload(unittest.TestCase):
    def one(self, page):
        found = tool.audit(page)["lists"]
        self.assertEqual(len(found), 1, found)
        return found[0]

    def test_fields_that_nobody_sees_are_named(self):
        element = ["$", "$L5", None, {"cars": CARS, "className": "grid"}]
        found = self.one(flight_page('1:I["chunk.js"]', "0:" + json.dumps(["$", "main", None, {"children": [element]}])))
        self.assertEqual((found["list"], found["records"], set(found["hidden"])), ("cars", 5, {"vin", "dealer.email"}))
        self.assertEqual(found["look"], ["dealer.email"])
        self.assertGreater(found["hidden_kb"], 0)

    def test_the_older_way_of_next(self):
        data = json.dumps({"props": {"pageProps": {"cars": CARS}}})
        self.assertEqual(self.one(f'<body>{BODY}<script id="__NEXT_DATA__" type="application/json">{data}</script></body>')["records"], 5)

    def test_markup_is_no_data(self):
        items = [["$", "li", str(n), {"children": f"Row {n}", "className": "row"}] for n in range(50)]
        self.assertEqual(tool.audit(flight_page("0:" + json.dumps(["$", "ul", None, {"children": items}])))["lists"], [])

    def test_a_long_text_between_the_rows_does_not_hide_what_follows(self):
        text = "Länge\n0:[not a row]"
        page = flight_page(f"a:T{len(text.encode()):x},{text}" + "0:" + json.dumps({"cars": CARS}))
        self.assertEqual(self.one(page)["records"], 5)

    def test_numbers_as_people_write_them(self):
        for written in ("12,500", "12.500", "12 500", "12\u00a0500", "12500", "$12,500.00"):
            page = tool.Page(f"<p>From {written} today</p>")
            self.assertTrue(tool.Shown(page).has(12500), written)
        self.assertFalse(tool.Shown(tool.Page("<p>12,501</p>")).has(12500))

    def test_values_are_never_printed(self):
        page = flight_page("0:" + json.dumps({"cars": CARS}))
        said = tool.words("https://example.com/", tool.audit(page)) + json.dumps(tool.audit(page))
        self.assertNotIn("d1@example.com", said), self.assertNotIn("VIN0000", said)

    def test_a_page_without_next(self):
        self.assertEqual(tool.audit("<p>Hello</p>"), {"html_kb": 0.0, "data_kb": {}, "lists": []})


if __name__ == "__main__":
    unittest.main()
