# Chrome DevTools MCP for development

Every project must make Chrome DevTools MCP available in each coding client used
for development. Set it up on the developer workstation during onboarding.
Existing projects apply the same check when adopting this Practice. A user-level
registration covers every checkout opened by that client.

## Connect the client

Install stable Google Chrome and provide Node.js 22.12 or a later supported LTS
with npm and npx on the client's PATH. Register the server named
`chrome-devtools` over stdio. If that name already exists, inspect the command
and arguments and update the entry in place. Preserve other MCP registrations.

**Codex**

```sh
codex mcp add chrome-devtools -- npx -y chrome-devtools-mcp@1.16.0 --isolated --no-usage-statistics --no-performance-crux
```

**Claude Code**

```sh
claude mcp add --scope user --transport stdio chrome-devtools -- npx -y chrome-devtools-mcp@1.16.0 --isolated --no-usage-statistics --no-performance-crux
```

For another MCP client, use `npx` as the command and pass the same arguments
from `-y` onward as separate strings. The server starts a temporary Chrome
profile. Use it for the project's local development URL, its approved private
preview and the public competitor walkthroughs in [design discovery](../design/discover.md). Keep the browser and its debugging connection on the
workstation. [Upstream client configuration and options](https://github.com/ChromeDevTools/chrome-devtools-mcp)

## Verify the connection

Open a new agent session and call `list_pages` on `chrome-devtools`. A successful
call lists a Chrome page, which can be `about:blank`. If the server is listed
but the call fails, check Chrome and the client's Node and npx paths and retry.
Repeat this check when the client, workstation or pinned server version changes.

For browser-visible changes, open the affected development page with the tool
and check the behavior under review. For example, reproduce a failed form
submission and inspect its console messages and network response. Storybook's
MCP and the project's automated tests keep their own checks.
