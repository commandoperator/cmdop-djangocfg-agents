# Local origins: one fixed address per app

Every frontend dev server and every Storybook on a workstation has one fixed address, its **canonical origin**:
`http://127.0.0.1:<port>`. Agents and people open exactly that origin. Services that trust an origin (a MapKit JS
token, an allowed-origins list, an OAuth redirect, a CORS rule) name exactly that origin.

Why: an origin is scheme + host + port. `localhost:3318`, `127.0.0.1:3318` and `app.localhost:3318` are three
different origins, so a token or allow-list entry made for one fails on the others. A dev server that silently moves
to the next free port changes the origin too, and may land on another project's port.

## Rules

1. **Bind 127.0.0.1** (one exception: [apps that rewrite to a locale path](#exception-apps-that-rewrite-to-a-locale-path)).
   Every local server listens on `127.0.0.1`, never `0.0.0.0` (it would be reachable from the
   network) and never `localhost` (it may resolve to `::1` first). The canonical origin is
   `http://127.0.0.1:<port>`, not `localhost`, not `*.localhost`.
2. **Host and port are in the script.** Each `dev`/`start`/Storybook script hard-codes both:
   - Next.js: `next dev -H 127.0.0.1 -p <port>` and `next start -H 127.0.0.1 -p <port>`;
   - Storybook: `storybook dev --host 127.0.0.1 --port <port> --exact-port` (the practice launcher
     [`storybook/storybook-dev.mjs`](../storybook/storybook-dev.mjs) passes `--host 127.0.0.1` and `--exact-port`
     unless given; pass your app's `--port`).
   A busy port is an error to resolve, never a reason to move. A script with no port (Storybook's default 6006,
   Next's 3000) is a defect.
3. **One port per app across the workspace.** Keep one port registry for all projects on the machine (one table:
   project, app, port, owner). A new app takes a free port and adds its row in the same change; changing a port
   changes the registry in the same change.
4. **Origin-bound services use the canonical origin.** A hand-issued MapKit JS token is signed for exactly
   `http://127.0.0.1:<port>` (the `@djangocfg/widget-catalog-map` repository script `scripts/mapkit-token.mjs
   --origin http://127.0.0.1:<port>` refuses wildcards). A Django-backed project lists the origin in
   `AppleMapsConfig.allowed_origins` under debug only.
5. **A port is not a permission to run.** The registry reserves addresses; it does not raise the machine's limit
   on concurrent local servers. Check what listens before starting one
   (`lsof -nP -iTCP -sTCP:LISTEN`), stop yours when done.

## Exception: apps that rewrite to a locale path

Next.js 16 normalises a `127.x` (or `[::1]`) host to `localhost` inside its URL handling. An app whose middleware
rewrites to a locale path (next-intl with `localePrefix: 'as-needed'` or `'never'`, which includes the
`@djangocfg/nextjs` i18n proxy, `createProxy`, by default) then rewrites `/x` to `http://localhost:<port>/en/x`
while the request came to `127.0.0.1:<port>`: Next treats the rewrite as external and the page ends in a 307/308
loop.

Such an app binds `localhost` instead: `next dev -H localhost -p <port>` (and `next start`), canonical origin
`http://localhost:<port>`, and its MapKit token and allowed origins name that origin. An app without locale
rewrites keeps `127.0.0.1`. The port registry records which host each app uses.

Containers keep their in-network ports; only ports published on the host follow these rules, and those are
published on `127.0.0.1` too.
