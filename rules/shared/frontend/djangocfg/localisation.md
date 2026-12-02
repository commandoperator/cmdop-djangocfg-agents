---
title: "Localisation with @djangocfg/i18n and next-intl"
status: current
version: "1.0"
audience: frontend, agents
last_reviewed: 2026-12-02
---

# Localisation with `@djangocfg/i18n` and `next-intl`

The recipe for the standard in `general/localisation.md`: where each piece lives in a django-cfg frontend and the
traps measured on real products. Routing, the shared locale cookie and the `/i18n/*` entries of `@djangocfg/nextjs`
are in [Next.js](nextjs.md).

## Layout

```
packages/<product>/src/i18n/
  locale-codes.ts          the one data-only list of the product's codes (and tiers)
  locales/<code>/messages/<feature>.ts
  index.ts                 the resolver: resolveSiteMessages(requested) -> { locale, messages }
apps/<app>/i18n/request.ts the server request config: calls the resolver, adds the app's own keys only
apps/storybook/.storybook  the preview provider and the locale toolbar: call the same resolver
```

- The three layers, each under its namespace: `@djangocfg/i18n` base, the product under its package name, the app's
  own. Later wins only inside its namespace.
- Do not copy a string out of `@djangocfg/i18n`; extend or override it in the layer where it belongs.
- Typed keys come from the source locale; `@djangocfg/i18n`'s typed base data and copy kit are the starting point, not
  product readiness: verify a framework language before advertising it.

## Traps

- **`useLocaleSwitcher()`'s `locales`** come from the module-scope `createRouting()` defaults (seventeen), not from the
  `createRouting({ locales })` the app passed. Pass the product's own list and discard the hook's:

  ```tsx
  const { locale, changeLocale } = useLocaleSwitcher(); // `locales` discarded
  i18n={{ locale, locales: [...productLocales], onLocaleChange: changeLocale }}
  ```

- **`t()` with a tag returns the key.** A message containing `<b>…</b>` must go through `t.rich()` with every tag
  supplied: `t.rich('vehicleCount', { count, b: (chunks) => <strong>{chunks}</strong> })`.
- **Server components resolve the locale from the request, never from `navigator`** (see the server-fetch rules in
  `general/accessibility-content-and-i18n.md`).
- **Storybook sets the document, not only the provider.** The preview decorator sets `<html lang>` and `dir` from the
  resolved locale, and records the `next-intl` and the django-cfg provider locales so the rendered gate can compare
  them. A Vitest-only prebundle of the framework i18n entries avoids a dependency reload in the story suite.
- **ui-core and widget strings.** English from a framework component without a prop (an aria role name, an icon button
  label) is a django-cfg fix: add the key to `@djangocfg/i18n` and read it in the component, then delete the product's
  ledger entry. Never fork the component to translate it.

## Gates in a django-cfg product

| Gate | Where it runs |
|---|---|
| Structure and value | a Node test in the product package (`messageGate`, `valueGate`), with negative fixtures; the reviewed-value ledger beside it |
| Rendered | a script in `apps/storybook` against the running Storybook: every Active locale, 390 and 1440, embed mode; a `--smoke` option (one story per family) is not coverage; the review ledger is a JSON file of exact entries |
| App | the real Next app: SSR text, metadata, `hreflang`, the switcher's list, at both widths |

Adding a locale: a scaffold script creates `locales/<code>/` from the source, registers the code in `locale-codes.ts`
as Mirror, and wires the request config; the value gate refuses Active until the values are translated.
