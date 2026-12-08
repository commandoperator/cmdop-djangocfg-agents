---
title: "The site assistant (stub until the Chat Harness V2/V3 release)"
status: stub
audience: backend, agents
last_reviewed: 2026-12-08
---

# The site assistant: where the truth is now

The full A-to-Z page is being rewritten after the Chat Harness V2/V3 release (`@dev/active/chat-public-audience`). Until then:
- Server contract (tables, `ChatKind`, `ChatService`, routes, caps, knowledge, attachments, trace, money): `django_cfg/modules/django_llm/agent/chat/@docs/`. Start at `README.md`; the checklist is `wiring.md`, the ready app is `chat-app.md`, actors are `actors.md`.
- Browser: `@djangocfg/widget-chat`, `widgets/chat/@docs/assistant*.md`.
- Public docs: `features/modules/django-llm/chat-harness`, `chat-monetary-admission`, `django-mcp/agent-chat`, `connect-assistants`.
- `frontend/djangocfg/assistant.md` (2026-11-11) is out of date on: monetary admission, attachments, TraceDoc, `ChatActor`, the public audience, knowledge `status:` (approved/draft), "call a human" (lead capture), MCP onboarding (setup button + consent route). Where it disagrees with `chat/@docs`, `chat/@docs` wins.
