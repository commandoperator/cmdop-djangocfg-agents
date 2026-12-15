# <Product> design

Copy this folder once to the product's `@design/` (beside `@docs/` and `@dev/`), replace `<Product>`, and keep it
current. The flow, its gates and formats are the base's `design/` pages (`@workflow/base/design/README.md`); this
folder holds the product's own facts and work only. Track: <greenfield | brownfield>. Shell: <application | site>.
Image tool and series: <the tool, and the series name its pictures use>.

## Where each stage lands

Backward design: generate first, pick and take apart, then structure, then render.

| # | Stage | Lands in |
|---|---|---|
| 1 | Discover | [discovery/](discovery/README.md): **first** `product-model.md` and `competitors.md` (business logic and competitor interfaces, then the skeleton), then `route-inventory.md`, `as-is.md` (brownfield), `captures/<date>/`; then [brief.md](brief.md) |
| 2 | Generate | [explorations/](explorations/README.md)`<date>-<family>/`: the agreed directions (three by default) and the prompts as sent |
| 3 | Pick and take apart | [assets.md](assets.md) "Picks": who chose the reference, their reasons, any feedback from the owner and the numbered ideas |
| 4 | Distill | [guides/](guides/README.md): identity, navigation, responsive, components, art direction |
| 5 | Structure | [wireframes/](wireframes/README.md) `l1-global-shell/` → `l2-contextual-shells/` → `l3-page-families/` → `l4-atlas/`; [specs/](specs/README.md)`<family>.md` from `family-template.md`, `route-coverage.md` |
| 6–7 | Render, accept | [visual/](visual/README.md) `family--composition--state.png`; the acceptance record in `assets.md` and the family spec |
| 8 | Cross-page review | [reviews/](reviews/README.md) |
| 9 | Hand off | [plans/handoff.md](plans/handoff.md); `specs/state-matrix.md`; [decisions.md](decisions.md) for every departure |
| 10 | Learn | [checkpoints/](checkpoints/README.md); [ROADMAP.md](ROADMAP.md) next action |

Always: [requirements.md](requirements.md) holds every owner requirement as one row, written in the same turn it is
said and walked in full before each prompt, render and story; [ROADMAP.md](ROADMAP.md) holds the current milestone
and the next action; [visual_new/](visual_new/README.md)
is the owner's inbox, emptied at the start and end of each cycle; [archive/](archive/README.md) takes what is
superseded, outside every active path.
