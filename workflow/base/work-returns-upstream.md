---
title: Product work returns upstream
status: current
version: "1.0"
audience: django, frontend, agents, maintainers
last_reviewed: 2026-12-01
---

# Product work returns upstream

Products move faster than the framework: a component, a hook, a workbench
script or a working practice is usually proven inside one product first. If it
stays there, the next product starts from an older copy and the public
repository falls behind what the organisation already knows. Source: owner,
2026-12-01 ("our local django-cfg, released to the public repository, lags far
behind what we built; next time, do not forget to bring it back").

## When it applies

At the close of every batch that produced something **general**: true in another
product with different data, brand and backend. Examples: a primitive or hook,
a Storybook harness or script, a dev-container recipe, a rule or a lesson, a
plan or journal format. Product data, brand, copy, SEO and page compositions stay
in the product.

## The procedure

1. **Classify** each new piece in the batch's checkpoint: `general` or
   `product`. When unsure, it is product until a second product needs it
   (design-system admission test).
2. **Move it to its owner** through [public upstream intake](contributing-upstream.md)
   when outside canonical development, or authorized canonical-source work
   ([framework updates](framework-updates.md)), not a copy: code to its package in the framework
   source, a rule to this shared rules tree, a workbench pattern to the
   canonical Storybook app and its `WORKBENCH.md`. Rewrite product names,
   hosts, ports and personal paths into neutral words.
3. **Leave a pointer** in the product where the piece used to live (what moved,
   where), and delete the product's copy once the framework version is in use.
4. **Record** the move in the product's plan row and in the framework's plan
   that owns the area. If it cannot move now, open a row there; a lesson that
   lives only in a chat or a product checkpoint is lost.
5. **Check the public projection** before calling it done: the release dry run
   shows the files, and a text search finds no host name, personal path, private
   project name or secret in them.
6. **Release is the owner's**: no publish, push or mirror without their word.

## Review questions

- Did this batch produce anything another product would want?
- Is it in the framework source, or only in the product?
- Would a reader of the public repository understand it without our machines,
  projects or people?
