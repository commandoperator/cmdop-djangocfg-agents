# Private previews and how an agent looks

How a page under work is reviewed and looked at: a private preview, never a port; the agent's own ways in. Part of [build-host.md](build-host.md).

## Reviewing: a private preview, not a port

- The dev server listens on the host's loopback; a person opens it through a
  private preview address (with CMDOP: `cmdop expose <port> --name <name>`,
  printed as `https://<name>-<workspace address>.cmdop.page`).
- **Or declare it on the container**, with no command (CMDOP machine 0.1.28+):
  label the dev container `cmdop.preview.name=<name>` (1–20 characters,
  a–z and 0–9, no dashes), and add `cmdop.preview.port=<container port>` when
  it publishes several. The port must be published on `127.0.0.1`. The
  preview opens with the container, stays 60 s after it stops, and keeps its
  address and sign-ins across restarts. A name opened with `cmdop expose`
  wins over the label. The machine's owner can turn labels off in its access
  policy. Adding the label is the same decision as exposing: the person who
  owns the machine makes it.
- A person at the host opens the exposure and confirms it; an agent never
  opens a port by itself. The machine's access policy lists which ports may be
  exposed; widening it is the owner's decision.
- Previews are private by default, signed in through the owner's workspace
  session; a guest gets a time-limited share link to one preview. A public
  exposure is a deliberate, separate switch and never carries an MCP endpoint.
- One preview per dev server and port; list before adding. The canonical
  [Storybook](../storybook/README.md#one-project-one-running-storybook) keeps
  its one private preview as the shared workbench. Retire obsolete
  Storybook exposures with their superseded services; close temporary
  noncanonical previews when their review ends. A preview is development
  access, not hosting.
- **The same tunnel serves production operator surfaces** (admin, dashboards, monitoring, side services): a
  label on the server machine's container, never a public hostname. Rule:
  [Operator surfaces are private](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/django/general/security-and-tenancy.md#operator-surfaces-are-private).
- **Expose it on the build host's own machine**, never from a laptop through a
  tunnel back to the host. A dev page loads hundreds of modules; through a
  laptop's single link they queue, time out, and one failed module leaves the
  story blank.
- Every project reviews its dev servers and Storybook this way; no SSH tunnel
  from a laptop. A link carries a few page loads and WebSockets at a time and
  answers a "busy" page with `Retry-After` on overload: one tab per Storybook.
- Before telling anyone a preview is ready, run an end-to-end probe (sign-in,
  app by cookie and by bearer, token revoked in a trap).

## How an agent looks at what is being built

- **The viewer is the agent's own browser**, never a headless browser started on
  the build host to look at pages. On the host, Linux fonts differ from a
  person's machine, waits break on portals and lazy images, there is no hover,
  it loads the shared server, and a private preview answers 401 to a browser
  that is not signed in.
- Ways in, in order: the platform's one-time preview link for the agent's
  browser (CMDOP MCP `previews_list`, then `preview_open{name}`: one preview,
  a few opens, minutes, signed in as the agent) where the platform offers it
  and the owner has turned previews on for that agent (opt-in, like screen
  access; a refusal means it is off, so ask the owner);
  a share link to one preview that the owner makes; a browser extension reading
  the owner's already signed-in browser, read-only.
- **Turning `preview_open` on for an agent** (CMDOP machine 0.1.35+): add the
  owner's CMDOP MCP connector once at user scope on the machine where the
  sessions run (`claude mcp add --scope user --transport http cmdop <the
  owner's contour>/mcp/`), sign in with `/mcp`; the owner allows it on the
  consent page and then grants the `http` class on that agent's row under
  Connections. Without `http`, `preview_open` is not listed at all;
  `previews_list` works with the ordinary grant. The agent may add the
  connector; the consent and the `http` grant are the owner's.
- Host browser automation is for **bounded automated checks and batch pictures**
  (browser-mode story tests, MCP test-run, axe, reference pairs, regression
  shots), not another interactive review environment. Ship fonts as webfonts
  and wait for the story's own ready signal. Reuse the pinned browser runner
  in the one workbench; no resident Chromium service or duplicate Storybook.
  Release browser processes on success, failure and cancellation.
- **Interactive review never uses Playwright.** Looking at a page, clicking
  around, checking a layout or a theme is done in the agent's own browser
  through the private preview. A Playwright or Puppeteer script, a host
  Chromium or a screenshot loop is not a substitute for that look, and is
  not started for it. A screenshot that the agent opens to judge a layout is such a
  look, whatever the script is called: automated screenshots are allowed only
  when a machine compares them (reference pairs, regression diffs, a visual
  matrix with its own assertions) inside a gate named in the
  `Browser automation:` row. Before any look, the agent tries the ways in
  above in their order and stops at the first that works; when none works,
  it follows "No preview, no bypass" and does not fall back to the runner.
- **Browser automation only for an explicit automated need**: browser-mode
  story plays, axe or other browser assertions, deterministic reference
  pairs and screenshots, responsive or end-to-end regressions. The stage plan
  names the need and the runner (`Browser automation:` row of the project's
  [stage table](../custom-template/stages.md)): the workbench's pinned runner,
  or `none` with the reason. A remote interactive review does not waive a
  required automated gate, and an automated gate does not replace the look.
- **One runner.** Reuse the pinned Playwright Chromium in the one canonical
  workbench. A separate runner is allowed only when that one cannot do the
  job: one-shot (`docker run --rm`), pinned by version and digest, bounded
  CPU, memory and time, scoped read-only mounts, removed in the same task.
  Never a persistent browser service, and never a per-agent or per-lane
  Playwright container.
- **Runner network.** A one-shot runner reaches the workbench through its
  network namespace (`--network container:<storybook>`) or the project
  network, not `--network host`: on the build host, Docker interface changes
  abort host-network page loads (`ERR_NETWORK_CHANGED`, 2-3 of 16 loads in
  CMDOP UI, 2026-12-07). Keep one bounded retry for that error only.
  When the dev server checks the Host header (Vite `allowedHosts` answers
  403 for `Host: storybook`), keep the check: the browser opens
  `http://localhost:<port>` and Chromium gets
  `--host-resolver-rules="MAP localhost <workbench container IP>"`; read
  `index.json` through the page, not a Node fetch. A gateway that listens
  only on host loopback is not a runner target: check it through the
  private HTTPS edge readback with a temporary grant, and run the browser
  matrix on the workbench origin (CMDOP UI Try: 1024/1024 loads, 0 retries).
- **Keep the pinned Chromium** in the canonical Storybook dev image while
  test-run and the required browser gates depend on it. A split image is
  acceptable only if it keeps one workbench and adds no second resident
  browser.
- **No preview, no bypass.** When the agent's own preview is unavailable
  (the platform lacks `preview_open`, or the owner has not granted it),
  ask the owner to review or use an already approved runner for the
  automated part. The look itself then waits for the owner; it is not done
  with the runner's screenshots. Never get around the grant with raw CDP, a new browser
  profile, a copied cookie or a public route.
- **Acceptance check** for a task with a UI change: the plan records the
  preview opened for review (name, commit, who looked), plus the automated
  gates and their runner, or `none` with the reason. Process listing after
  the task shows no leftover browser or runner container from it. The release report says
  what the page was looked at with (`preview_open`, owner share link, owner
  browser extension, or `not looked at: <reason>`); a PNG from the runner is
  not an answer.
- The owner chooses which machines a connected agent may reach; a machine
  left out is out of reach for its previews too.

For the Django-CFG workbench, `docker-cfg/frontend/apps/storybook/WORKBENCH.md` sections 2 and 4 describe the image and private preview. A standalone frontend records its own commands in its stage table.
