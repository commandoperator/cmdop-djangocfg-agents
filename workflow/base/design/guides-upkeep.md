# Keep design guides alive

A project's design guides (art direction, layout and responsive contracts,
component and page-composition rules) are working documents, not a record:
refresh them, consolidate them, keep rethinking them, remove filler,
reorganise them when they grow.

- Every owner design requirement is first a row of `requirements.md`, in the
  same turn it is said; the guide that owns the topic explains it and cites the
  row id, in the same change as the code. Never only in a plan row or a chat.
- A guide line that contradicts a register row is a defect: fix the line, or
  record the owner's change as a new row that supersedes the old one.
- At each batch closure that touched UI, re-read the guide sections the batch
  relied on: merge duplicates, delete superseded lines (keep the decision, drop
  the narrative), move a page-specific note to its page, lift a repeated page
  note into a general rule.
- A general lesson (true in another product) goes into the shared rules'
  page-composition list upstream, not only into the project's guide.
- In the periodic workflow review, read each guide whole: shorter and sharper
  than last time, every rule matching the shipped UI, nothing that lives only
  in a report. Record what was consolidated.
