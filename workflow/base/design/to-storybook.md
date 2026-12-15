# From an accepted reference to a story

The hand-off follows [Storybook first](../storybook/README.md) and the
workbench runbook (`WORKBENCH.md`); this page adds what the design flow
requires of it.

## Precedence

- **The visual reference owns composition**: which blocks a page has, their
  order and weight. The wireframes own information architecture; existing code
  supplies parts (components, hooks, formatters). When they disagree, the
  reference wins on layout and the product's truth wins on promises: a figure
  the data cannot back is not drawn as if it could.
- **Build the structure the design asks for from parts that exist.** Look for
  the framework's component first, then the product's own, and write a new one
  only when neither fits, in the framework's way.

## Typed mocks and API asks

A block the API cannot feed yet is drawn from a **typed mock**: the same type
the live host will pass, in a fixture marked synthetic, with the missing field
written as an **API ask** in the plan row. The component never fetches; the
live host swaps the fixture for the generated hook and the component does not
change. A figure that only a missing history could give (a trend, a change over
time) is drawn only when the host passes it, so the live page shows nothing
rather than an invented number.

## The reference beside the story

Every page story carries its references in the Design panel from one map of
page to references (visual concepts first, then mid fidelity, then the
wireframe), and a source-text test fails when a page story has none. The
`pair` script and the Compare view put reference and story side by side.

The owner picks in Storybook too (where it sits in the tree: [sections and pages](../storybook/structure.md)): a `Reference/Backward design` story per
surface shows the current screen beside each generated one, with their
numbered ideas, so the pick happens where the build will be compared. A
product without a Design panel adds `@storybook/addon-designs` and maps each
page story to its references.

When a selected reference has been revised, link the [comparison and its decisions](generate-first.md#revise-a-selected-reference) to the editable wireframe and the specific story, state or component that implements each retained detail. Reuse the same task when comparing the implemented story with the chosen revision.

## The done gate

A page row closes only when:

1. the story is compared with its reference at 1440 and 390, both themes, and
   the comparison is reviewed;
2. the story is checked against every bearing row of the owner's requirements
   register (`requirements.md`), not only against its reference; a row the
   reference itself breaks is a departure too;
3. every departure is either fixed or a **recorded decision** (RD) in the
   design folder's `decisions.md` (naming the register row when it departs from
   one), listed in the plan row as the deviation list:
   a block dropped for missing data, a control that needs an API, a photo that
   waits for art, a renamed page;
4. the gates passed once for the batch (type-check, tests, the story suite).

Green tests alone are not done; a reference followed silently is not done.

## Slices

A large page is built in slices, each a coherent batch with its story and its
plan line: the structure and the main state first, then the selected and
secondary states, then the extra tabs and sections. A section with no content
yet is an RD, never a dead tab or button.
