---
title: Localisation
status: current
version: "1.0"
audience: product, frontend, qa, agents
last_reviewed: 2026-12-02
---

# Localisation

How a product ships in several languages without English leaking through. Ownership, interface copy versus content,
server-side content translation and layout for long languages are in
[Accessibility, content, and i18n](accessibility-content-and-i18n.md); this page is the standard for the dictionaries,
the gates that prove a page is translated, and the design faults that keep producing English. The framework recipe
(`@djangocfg/i18n`, `next-intl`, Storybook) is the `djangocfg/localisation.md` page beside the `general/` rules.

Which products need it: any product with more than one published locale, or one about to add one. A single-language
product still follows "words are resolved at render" and "a shared component returns facts", so adding a language
later is a dictionary, not a refactor.

## Locales are published in tiers

Each product keeps one data-only list of its locale codes (a module that exports codes, nothing else), and every
consumer reads it: the routing, the switcher, the message resolver, the Storybook toolbar, the gates. Several hand-kept
lists drift; one of them always advertises a language that has no dictionary.

| Tier | Meaning |
|---|---|
| Source | the language the typed schema is written in (usually English) |
| Active | translated, reviewed, advertised in the switcher, the sitemap and `hreflang` |
| Mirror | routed but not yet translated; serves the source text, never advertised |

**MUST** let the tier, not prose, decide what is advertised. **MUST** refuse to promote a locale to Active while its
values are still identical to the source (the value gate below). Adding a locale is a scaffold command that creates
its dictionary files and registers the code, not hand-edited imports.

## The dictionary lives in the package that owns the words

A product's words live in its product package, under one namespace per feature, not in the app directory: an app is
a shell, and a branded copy of an app would fork a dictionary held there. The app composes three layers, each under its
own namespace: the framework base, then the product, then the app's own few keys. **MUST** nest each layer; a flat
spread lets an app key silently shadow a product one. **MUST NOT** copy a framework string into the product
dictionary; owning it means re-translating it on every framework upgrade.

**MUST** compose the messages in one resolver (locale in, messages and resolved locale out) used by the server
request config and the Storybook preview alike. Two compositions drift, and the story then proves a dictionary the
site does not ship. An unsupported preview locale resolves both the messages and the provider locale to the source.

## The source is not the page

A source scan and the server HTML both miss most English. **Neither can see:**

- text that mounts after hydration: lists, drawers, pagination, dialogs and other portals;
- a key that fails to resolve and renders as its own dotted name (in the source it looks like a correct call);
- `aria-label`, `title`, `alt`, `placeholder` and `sr-only` text, which a screenshot also hides;
- English built inside a shared package, where there is no key to find.

So "localised" is claimed only after the rendered gate.

## Three gates, and only one of them sees a page

| Gate | Proves | Fails on |
|---|---|---|
| **Structure** | the dictionaries agree | a key missing either way; a blank value; an ICU variable, `select` branch, explicit plural case or rich tag that differs from the source (parse with the installed ICU parser; plural categories may differ by locale) |
| **Value** | the words were translated | a value byte-identical to the source, unless an exact reviewed entry (locale, key, value, reason) allows it; an unused entry also fails |
| **Rendered** | what a reader sees | in every Active locale, at a phone and a desktop width, per story or page: a missing or duplicate render, a raw key, a page or console error, horizontal overflow, the document `lang`/`dir` or the provider locale not matching, visible or accessible text identical to the source state with no reviewed entry |

Rules for the gates:

- **No broad patterns.** An allow-list of what data "looks like" (a trim ending in a year, a lowercase marketplace
  id) is a guess about today's data and a hiding place for real English. Exceptions are exact: story or key, locale,
  value, reason. The ledger starts empty; an unused entry fails, so it cannot rot.
- **A gate that can skip can lie.** The rendered gate fails when no server or Storybook index answers; it is never
  folded into a fast check where it would pass silently.
- **Render-only is render-only.** Run stories in embed mode with plays off, so English play assertions cannot pass
  as locale failures; a state that only a play reaches needs its own locale-safe args or interaction test. Render
  checks never replace localised interactions, axe in each locale, and the real app's SSR, metadata and SEO checks.
- **Negative fixtures prove each gate fails** on the thing it claims to catch.

## Mark the data; never pattern-match it

**MUST** mark an element that renders stored data (a brand, a model, a place name, a marketplace, a person's name)
with a provenance attribute such as `data-source="db"`, at the component that renders it, and let the rendered gate
skip it by provenance. **MUST NOT** mark interface copy as data to quiet the gate. **MUST NOT** translate a brand,
model or product name; a translated marque is the defect.

## Design faults that keep producing English

Each of these shipped English to every reader for months in a real product, and none was a missing key.

- **A shared component returns facts, not words.** A component that takes a word as a prop ("the failing subject")
  gets English from every caller. Take a translation **key** from a union, or return a union and let each surface say
  it. A contract a type cannot enforce gets broken.
- **An optional translator is an English enum.** `formatEnum(value, translate?)` that title-cases the code when the
  dictionary is absent shows `Cvt`, `Dct` wherever one caller forgets it. The dictionary parameter is required.
- **Words are resolved at render; config holds identity only.** A module-scope constant and a default parameter value
  are evaluated before any request, so before any locale. Config holds `slug`/`value`; the word comes from a `Record`
  over the union, exhaustive so a new member fails the type check.
- **A message with markup needs the rich call.** Passing a message with tags to the plain translator returns the key
  itself as visible text in some libraries (`next-intl`). Messages with tags go through the rich API with every tag
  supplied.
- **Name a key for what it means, not where it sits.** The key is the translator's only context. `specRange` beside the
  spec rows, used for a price range, was translated as an electric car's driving range in two languages.
- **The switcher offers the locales that exist.** Read them from the product's own code list, never from a framework
  default list.

## Text the product does not own

English that comes from a shared package with no prop to override it (an icon button's label, an aria role name) is
listed in the rendered gate's ledger with its owner and a tracked upstream fix, not failed and not forked. **MUST**
delete the entry when the package ships the fix; the gate then proves it landed.

## Done means

A locale is Active, and a page family is localised, when the structure and value gates pass, the rendered gate passes
at both widths for every story of the family, localised interactions and axe pass, and the app's SSR shows the same
words with the right `lang`, metadata and `hreflang`. A green Storybook suite alone is not publication readiness.
