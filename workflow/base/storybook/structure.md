# Storybook: sections and pages

Owner, 2026-12-03. One product Storybook had about a thousand entries in 92
groups: the largest held 83 stories, built screens sat next to phone ideas,
rejected renders and adapters, and nobody could find a screen without search.
Regrouped by the tree below (same stories, same IDs) it became 142 groups,
the largest 19, and every screen is reached in three clicks. This page is that
tree as a rule for every product Storybook. How stories are written:
[Storybook first](README.md). A package library's Storybook (the
framework's own) is ordered by package, then component, and is not covered here.

## The roots, in this order

| Root | What is in it | What is not |
|---|---|---|
| `Current design` | The product as accepted and built: a screen atlas first, then one branch per platform (`Web`, `Desktop`, `Mobile` once a native app exists), then the user's job, then the page with its states as stories | ideas, candidates, adapters |
| `<Platform> design` (e.g. `Mobile design`) | Stage-0 work for a platform that has no accepted screens yet: `Ideas` (original boards), `Wireframes` grouped by flow, `Render candidates` with `Unaccepted` kept apart, hand-offs. A page moves to `Current design` when it is accepted | anything that claims the app exists |
| `Reference` | What the build is compared with: approved HTML/visual references per platform and job, `Compare`, `Shared patterns`, `Research`, `Exploration`, the backward-design picks | live components |
| `Components` | `UI primitives` (button, card, select, ...) then `Shared` product views by job, used by the pages | whole pages, fixtures bound to one host |
| `Integration` | Adapters that bind components to a host (per platform, then job) and shared integration fixtures | design work |
| `Legacy` | Old layouts and flows kept for history, `Previous layouts` and per platform | anything to be promoted again |

Set the order once in `.storybook/preview` (`storySort.order` with the roots
above; a `Welcome` or docs page may come first). No custom manager tree.

## Inside a root

- **Level 3 is the user's job**, with the same names in every root and platform
  (`Activity`, `Connections`, `Settings`, `Entry`, ...): a job lines up across
  `Current design`, `Reference`, `Components`, `Integration` and the design
  roots, so a page, its reference, its parts and its adapter are found by the
  same word. Never group by file, technology or alphabet.
- **A group holds at most about 20 stories.** A larger one is split by job or
  flow, not into numbered buckets. A page's states are stories of that page, not
  pages of their own.
- **Platform first, shared second**: `Web`, `Desktop`, `Mobile`, then `Shared`
  for what really serves several. On mobile, iOS and Android are separate only
  where they differ (system chrome, navigation); otherwise one story with both
  frames.
- **Status is a place, not a word in the title**: an unaccepted render lives
  under `Render candidates/Unaccepted`, an accepted one moves; an old layout
  moves to `Legacy`. Titles never say "new", "v2", "final" or "old".
- **Wireframes are grouped by flow** (entry and account, core and inspection,
  activity, notifications), each story one flow with its screens in order.
- **One story, one place.** A component lives in `Components`; a page imports it.
  No copies of a story under a second title; link instead.

## Moving stories without breaking anything

A regrouping is a change like any other, done in one lane and checked:

1. Keep every story and docs ID. Set the old ID explicitly on moved stories
   (the CSF parser's `parameters.__id`, a distinct meta `id` per new group), so
   links, design maps, parity tests, review URLs and comments keep working.
2. Save the old index (IDs and titles) as the baseline; a test checks that every
   baseline ID still exists and that no extra or duplicate ID appeared.
3. Look stories up by exact ID in maps and tests, never by title prefix: a
   prefix lookup is what breaks when titles move.
4. Restart the dev Storybook after adding, moving or renaming story files: its
   importer map is built at start, so a new file can be listed in the index and
   still fail to load. Then check the built index (count, groups, largest group),
   render one story from every group in a browser, and screenshot the sidebar
   with the roots in order.
5. Publish a revision-qualified private review link ([previews](../host/build-host.md));
   earlier review links stay open until their reviews close.

## Review links to a Storybook

A link sent for review names the revision (`/review-<sha>/...`), not a moving
alias, and is kept until that review is closed in the plan; a refresh never
rewrites or deletes it. The static server sends `Cache-Control: no-cache` for
the mutable entry files (`index.html`, `iframe.html`, `index.json`,
`project.json`); hashed assets may be cached for good. A story that seems
missing after a refresh is first checked with a fresh index, not rebuilt.
