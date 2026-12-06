# Reviews, acceptance and checkpoints

## The review score

Every high-fidelity candidate is inspected as rendered and scored on five
criteria, 0–2 each (fractions allowed):

| Criterion | Evidence |
|---|---|
| Visual appeal and craft | Imagery, type, colour, polish |
| Composition and hierarchy | A clear focal point, rhythm, readable structure |
| Navigation and UX | Discoverable actions, sensible information architecture |
| Design-system consistency | The same identity, shell, tokens and components |
| Product character | Distinctive, coherent, right for its audience |

At least **9/10** to progress. Scores are editorial judgement, not
measurement. Below the line, revise the weakest aspects and keep what works; if
attempts stagnate, change the brief, the reference or the method, and report a
real blocker rather than inflate a score. Wrong product identity or a
confusing layout is always corrected; small generated-text errors may wait for
implementation. Structural wireframes are judged on usability, coverage and
coherence, not decoration.

The 9/10 acceptance gate starts at design milestone 6. If the owner requests editorial ratings for earlier directions, record the reviewer, criteria and tradeoffs for each version. The owner or their explicitly named delegate then records the selection and the ideas to carry forward. Follow the [selection record](generate-first.md#pick-and-take-apart-stage-3).

## Acceptance record

Before the next candidate, in the same cycle, record:

- family, composition, state; score and decision (accepted direction, revise,
  rejected); owner feedback kept separately;
- the evidence: the image id or path, intake status;
- what to keep, what to correct, capabilities the product lacks, the real data
  needed, and the acceptance tests, in the page's spec (`specs/`);
- the `assets.md` entry linking that spec; `ROADMAP.md` with the actual next
  action.

A rejected or off-target image gets a one-line reason and the next action; its
family never advances as accepted. Visual direction, file intake, technical
acceptance and owner approval are four separate facts. If the record cannot be
written, say so and keep the decision for the retry.

## Checkpoints

`checkpoints/<date>-<slug>.md`, listed in `checkpoints/README.md`, at: a phase
completed, an architecture reversed, a hypothesis failed, an owner decision
that changes the process, an implementation evidence gate. Each records what
changed, why, the evidence, the collaboration insight, the artifacts affected,
the limits, and the next validation. A reconstruction after the fact says so.
A checkpoint does not duplicate the roadmap.

## Process review

At the end of each material iteration and before the next phase: what worked,
the bottlenecks, unnecessary steps, duplicated responsibilities, what to
automate, and whether the approach still serves the product. Record the
decision (change, or keep with the reason) in the current checkpoint; fold
proven lessons into the section that owns them; archive what they replace.
No parallel backlog.

## Cross-page review

Before implementation: the accepted screens side by side, representative
journeys walked end to end, the shell, navigation, repeated actions, component
drift and return paths checked. A material inconsistency is fixed in the guide
that owns it.
