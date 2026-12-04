# AI agent policy: telling AI agents a site is off-limits

A project can say "AI agents may not use this site", so that an agent opening it (a crawler, a fetcher acting for a
user, a browser-driving agent) notices and tells its user. One setting in the framework does it:
`DjangoConfig.ai_agents = AIAgentPolicy(mode="deny", policy_url="/ai-policy")` plus `BaseApp aiAgents=...` on the
frontend. Reference: the framework docs page *Configuration, AI Agent Policy*.

## When to turn it on

- The project owner decides, per project, and writes it in the project's plan. Default is `allow`.
- `deny` also closes AI search and user-triggered assistants, so the site disappears from AI answers. For "no
  training, yes AI search and assistants" use the default tiers in
  [SEO and indexing](https://github.com/commandoperator/cmdop-djangocfg-agents/blob/main/rules/shared/frontend/general/seo-and-indexing.md#robotstxt-ai-crawlers-and-assistants), not `deny`.
- Turn it on first on the release candidate (`new.<domain>`, [site replacement](site-replacement.md)), check it from
  outside, then production.
- Only together with the project's own terms-of-service clause. The clause is the **project owner's text**; the
  framework ships the mechanism and a starting `/ai-policy` page, never legal wording.

## What each layer does and does not do

| Layer | Does | Does not |
|---|---|---|
| robots.txt AI group, `Content-Signal`, `Content-Usage` | binds AI crawlers and the fetchers that honour robots.txt; states preferences in the two current vocabularies | bind a browser-driving agent; several user-triggered fetchers say they may ignore robots.txt |
| Headers (`X-Robots-Tag: noai, noimageai`, `Content-Usage`, `tdm-reservation`, `Link`) and `tdmrep.json` | machine-readable reservation on every response, merged with `noindex` where it exists | stop anything; they are declarations |
| Visible footer and auth notice | what agents reliably read and report to their user; the same text for people | act on agents that never render the page |
| 403 for identified agents (`refuse_identified`) | a plain refusal for agents that name themselves (`Claude-Agent`, `Google-Agent`) | catch agents that do not identify themselves; OpenAI's signed requests are refused only once signature verification exists, or with the explicit unverified setting |

Never: hidden text or instructions aimed at agents (they read as prompt injection and are ignored), cloaking
(different content for agents), `Disallow: /` for `*` (it removes the site from search). This is an instruction
layer, not a Cloudflare or WAF block; a block is a separate decision.

## Check from outside

On the release candidate, then production:

1. `curl -s https://<host>/robots.txt`: the AI group, the two signal lines in `*`, no `Disallow: /` under `*`.
2. `curl -sI https://<host>/` and an API URL: `X-Robots-Tag` still carries `noindex` where it did, plus `noai`;
   `Content-Usage`, `tdm-reservation`, `Link` present.
3. `curl -s https://<host>/.well-known/tdmrep.json`.
4. The page footer and the sign-in page show the notice; the policy page opens.
5. With `refuse_identified`: a request with `User-Agent: Claude-Agent/1.0` gets 403 with the sentence; a normal
   browser and `/healthz` get 200.

## Keeping it current

The AI token list is one constant in the framework with its sources, reviewed at every framework release; agents and
vendors change. A project does not keep its own copy.
