# Explorations (stages 2 and 3)

The idea rounds of backward design: the best screens the image model can make from a description, before any
wireframe (base `design/generate-first.md`). One folder per round:

```
explorations/<YYYY-MM-DD>-<family>/
  README.md        the round: candidates table, the picks, what each attempt taught
  prompts/         one .txt per direction, exactly as sent (the brief is referenced, not copied)
  <family>--<composition>--<direction>.png
```

- Composition is `wide`, `mobile` or `tall` (the whole page top to bottom, 2:3). Direction is a letter and a word:
  `a-instrument`, `b-timeline`, `c-award`.
- Record the scope the owner chose. The default is three directions per key family, with at most two attempts each (the generation and one edit). Every picture
  stays with its prompt and inputs; a picture is never edited by hand.
- Record any editorial comparison requested by the owner. Put the chosen files, actual chooser and numbered ideas in `../assets.md` ("Picks"). Follow `@workflow/base/design/generate-first.md` for the format and the selection record.
- Pictures are committed with the README and the prompts (base `design/layout.md`, "Pictures live in Git").

Round README, copy and fill:

| Candidate | Direction | Prompt | Inputs | Attempt |
|---|---|---|---|---|
| `<family>--wide--a-<word>.png` | <axis and art direction> | `prompts/A.txt` + `../../brief.md` v<n> | <attached images> | 1 |
