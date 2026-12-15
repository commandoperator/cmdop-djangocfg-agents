# <Product> owner's requirements register

Every owner statement about the design is one row here, written in the same
turn it is said. Read the whole table before each prompt, wireframe, render or
story, and check the result against every row that bears on it, not only
against the last accepted picture.

- **Ids:** `T-NN`, never reused.
- **The owner's words** are quoted as said, with the date. An agent's
  inference is not a requirement: it goes in a guide and cites a row.
- **Changing a requirement appends a new row.** The old row is struck through
  (`~~…~~`) and links to the row that replaces it; it is never deleted.
- **Where checked:** the stage and artefact that prove it (a prompt line, a
  wireframe block, a render review, a story, a test).
- Guides, specs, `decisions.md` and family notes explain a requirement and
  cite its id; none holds a requirement without a row. A line elsewhere that
  contradicts a row is a defect.
- A departure from a row is a recorded decision in `decisions.md` that names
  the row.

| Id | Requirement | Owner's words, date | Where checked | Status |
|---|---|---|---|---|
| T-01 | <what must hold, in one line> | "<quote>", <YYYY-MM-DD> | <stage, artefact> | active |
| ~~T-02~~ | ~~<superseded requirement>~~ → T-03 | "<quote>", <YYYY-MM-DD> | — | superseded |
