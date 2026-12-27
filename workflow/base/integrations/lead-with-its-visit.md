# A lead brings what the site knows about its visitor

From django-cfg 2.4.273 and npm core 2.1.796. With a lead somebody reads where the person is, how they found the site, which pages they saw and how long they were active. The mechanism is the framework's; the words of
the letter and the wish to send it are the project's.

## Order

1. **The browser.** `BaseApp` remembers the visit. An app that mounts another provider adds `visitMemory()`; check with `window.analytics?.visit()` in the console of the live page. Addresses that open something for whoever has
   them are left out by common words; add the site's own: `analytics={{ visit: { private: [...] } }}`.
2. **The form** sends `visit: readVisit()`. It is no reason to wait and no reason to fail.
3. **The serializer** takes `visit = JSONField(required=False, allow_null=True, write_only=True)`. A stricter field would refuse a person for a slip of the page.
4. **The view:** `visit = visit_of(request, said)`, kept as `visit.wire()` on the project's row. Out of every fingerprint that recognises a repeat: a second press has seen other pages and is the same lead.
5. **City and region** need "Add visitor location headers" on the zone and `visitor_geo.level = "city"`. Without them the country arrives.
6. **The letter:** leave out what is not known; show active time and never the difference of two dates; the person's own clock from `timezone`; escape everything, a visitor wrote it.
7. **Another system** (`LeadReceiver`): ask its operator, then `django_leads.client.check(body)` with the project's own key, and only after its "stored" `visit=True`. A receiver that does not know the field refuses the lead.

## Proof

- The [form check](../release/stages.md) with a way of its own for the visit: its lead brings one page, the view proves it. So a broken visit is red while leads still come.
- Once by hand: in by an address with `?utm_source=test&utm_medium=cpc`, two pages, a second tab, the form from there. The row says `paid_search`, both pages, and nothing of a reset link.
- The reference is the contact form of the example project (`apps/contact`, the demo's `/contact`).

## What it is not

No recording of the screen, no heat map, nothing that was typed and not sent. No IP address, user agent or coordinates in the lead. And no ground for a decision: a visitor can write all of it.
