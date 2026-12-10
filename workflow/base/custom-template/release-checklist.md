# Release checklist (copy into the roadmap plan before stage 4)

When copying this checklist from the project guide into a roadmap plan, adjust the links to the installed
`@workflow/base/` relative to that plan and open them from their final location.

Tick each row with its evidence: a commit, a URL, a command and its output. A row that does not apply says why.
The order follows the [stages](../release/stages.md); the search rows follow [site replacement](../release/site-replacement.md).

## Stages 0–2: built and integrated

- [ ] Every page and state of the roadmap has accepted references (stage 0).
- [ ] Every affected page has stories, compared with its reference, light and dark, 390 and 1440, axe clean (stage 1); same HMR workbench, source/index evidence, no routine static build.
- [ ] Live data through generated clients; components unchanged from their stories (stage 2).
- [ ] Gates green once on the batch: type-check, tests, story suite, `make practice-check`.
- [ ] Framework and Practice status checked with official published pins; exact locked and installed
  identities verified. Any allowed unrelated frozen-release delta has the explicit reviewed admission receipt,
  not a guessed waiver. Unknown/affected stale inputs HOLD.

## Stage 3: release candidate

For a documented inapplicable stage under [stage applicability](../release/stages.md#the-line), record the
reason and the actual required artifact/isolated acceptance and rollback evidence instead of inventing a
public hostname.

- [ ] Built from commit `<sha>` of `main`, clean tree; the same commit is the one stage 4 will deploy.
- [ ] Served at `https://new.<domain>` (or the staging host) by the shared Traefik labels; no nginx in front.
- [ ] After every recreate, the route gate polled until the router converged (edge 404 retried, app answers fail fast,
  consecutive passes), not one probe right after `healthy` ([stages](../release/stages.md#rules), rule 8).
- [ ] Browser journey steps start after `load` or the hydration marker, not after `DOMContentLoaded` ([stages](../release/stages.md#rules), rule 9).
- [ ] Isolated data: no production database, no real leads, payments or emails from forms.
- [ ] `x-robots-tag: noindex` on `new.` from the edge rule; nothing noindex or `Disallow` baked into the build.
- [ ] `new.` is in no sitemap, no Search Console, no link from the live site; canonical points to itself or is absent.
- [ ] Search baseline written (clicks, indexed pages, top URLs) and the redirect map checked on staging paths.
- [ ] Performance and the forms checked on staging.
- [ ] Data way back written in the plan ([data safety](../release/data-safety.md)): reversible migration tried once on a copy,
  or forward-fix only; new databases and media folders registered in the host backup; its last restore test green
  for this project's databases (snapshot id and time recorded).
- [ ] AI agent policy as the plan decides ([AI agent policy](../release/ai-agent-policy.md)): with `deny`, robots.txt,
  headers, `tdmrep.json` and the visible notice checked from outside; the terms-of-service clause is the owner's.
- [ ] The owner (or a reviewer session) looked at it and said go.

## Stage 4: cutover

- [ ] Rollback ready: exact previous source/image and effective installed dependencies/data contract retained, tested way back recorded. Verify the candidate image ID and credential gate before activation; no implicit rebuild.
- [ ] Release dump of every database the release writes, minutes before the switch, with its MANIFEST (time, commit,
  SHA-256, object count); restored once into a throwaway database for a migration that rewrites tables.
- [ ] The live host's router moved to the new build in one reviewed change.
- [ ] Right after: no noindex on the live domain; `robots.txt` allows crawling and names the sitemap; canonicals on the
  live domain; sitemap URLs 200; redirect map answers 301 (sample plus top URLs); the project's monitors green.

## Stage 5: after

- [ ] Sitemap resubmitted; coverage watched daily for a week; a report written.
- [ ] `new.<domain>` either kept as the next staging address or removed from DNS, edge rule and labels in one change.
- [ ] Labs and superseded builds reviewed by their owner; proved disposable resources retired, current/previous and protected/open-plan references kept, holds and measured device deltas recorded.
- [ ] Release dumps reviewed under the approved data-retention and recovery policy; authorized retirement or explicit hold recorded.
