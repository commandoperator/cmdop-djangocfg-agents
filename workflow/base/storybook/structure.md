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

There is no `Legacy` root (owner, 2026-12-17). When a page in `Current design`
is replaced, its old stories are deleted together with the old renderer, in the
same change or the next one; the story IDs leave the baseline in that change.
History and rollback are git, not a second renderer kept alive in Storybook: a
kept old layout is still built, type-checked and played, keeps imports to code
nobody ships, and is mistaken for a reference. An old layout worth comparing
against is a picture or a link to the commit in the plan, not a story.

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
  under `Render candidates/Unaccepted`, an accepted one moves; a replaced page
  is deleted (see above). Titles never say "new", "v2", "final" or "old".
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
5. For ordinary review, record the current LIVE private Storybook link,
   exact served Git SHA, story IDs, index digest and reference/Compare
   screenshot evidence. Do NOT run a static Storybook build merely
   because a story moved or the owner is reviewing it. A frozen
   navigable review-<sha> snapshot is a separate owner-approved rare
   exception when this source-bound evidence is insufficient; existing
   open immutable reviews remain available.

Routine edits follow the [live-first refresh and rare immutable exception
policy](live-first.md). Preserve stable story IDs, and validate a new
importer after one supervised dev-process restart if necessary.

## Review links to a Storybook

Distinguish **two kinds of links** explicitly:

- The one live private dev Storybook is a MOVING preview. Normal design
  review uses it with an immutable evidence record: source Git SHA,
  exact story IDs, index digest, reference/Compare screenshots, and
  review outcome. It is not a frozen interactive artifact, so never
  present its current URL as if it could show an old source forever.
- A previously published review-<sha> static link IS a frozen snapshot;
  keep it until that specific review closes. Create a NEW frozen
  interactive link only for an independently approved, rare case
  where a navigable past state is required after the live source
  moves and the recorded evidence bundle is insufficient. Verify the
  full source/image inputs and admitted resource budget first.
  Never silently regenerate or overwrite a still-open review.

The static server sends Cache-Control: no-cache for mutable entry
files (index.html, iframe.html, index.json and project.json); hashed
assets may be cached. If a live story seems missing, check the fresh
index, source mounts/importer and real dynamic import BEFORE building.
