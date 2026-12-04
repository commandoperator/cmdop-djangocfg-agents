---
title: Contributing upstream from any development environment
status: current
version: "1.0"
audience: agents, developers, maintainers
last_reviewed: 2026-12-05
---

# Contributing upstream

The public intake for general Django-CFG improvements is
[commandoperator/cmdop-djangocfg](https://github.com/commandoperator/cmdop-djangocfg).
An agent or developer working outside the framework's canonical development
environment uses this path on any machine, server, cloud or CI worker.
No private source checkout, internal mailbox, CMDOP account or particular
infrastructure is required.

## Issue or pull request

- [Search Issues](https://github.com/commandoperator/cmdop-djangocfg/issues)
  before opening one. Use a GitHub Issue for an idea, bug, general API
  improvement, documentation or practice request. Name the exact affected
  PyPI `django-cfg` or npm `@djangocfg/*` package/version, runtime versions,
  expected/actual behavior, minimal portable reproduction, impact and
  compatibility concern. Add a proposed API and regression test when useful.
- Use a focused [pull request](https://github.com/commandoperator/cmdop-djangocfg/pulls)
  from a fork/feature branch for a tested code or documentation change.
  Link the issue, list the actual checks and known limits, flag breaking
  changes, and include a concise changelog note when relevant. Do not bump
  release versions, publish packages or change release pointers.
- Security vulnerabilities belong in the repository's private security
  reporting channel if enabled, or a privately agreed maintainer contact.
  Do not post sensitive details in an Issue or PR.

Examples: a Python report names `django-cfg`, Python/Django versions,
a small synthetic config and expected exception/test; an npm report names
`@djangocfg/api`, Node/React versions, a minimal synthetic browser scenario
and an exact regression test. A measured performance symptom is not proof
of its cause: distinguish baseline measurements from demonstrated changes.

## Public boundary

Remove personal/customer data, private project names, hostnames, local paths,
credentials, cookies, auth headers, private source or stack traces, release
receipts and internal plan URLs. Use synthetic fixtures and public
interfaces. A proposal is not authority to expose private material or
perform a deployment. The maintainers keep any internal owning plan
private, linking the public issue in the internal direction only.

## Maintainer lifecycle

The public framework repository is a reviewed projection of canonical
source. Maintainers triage and deduplicate issues, acknowledge the public
request, reconcile or port reviewed patches into their owning source,
run canonical gates, and publish through the authorized package or
practice pipeline. A public PR can be accepted as a proposal where
direct mirror merge is not appropriate. Preserve contributor credit.
Report the exact public release/changelog and close the issue/PR when
the fix is actually delivered, not merely committed. No consumer releases
the framework or edits generated/shared copies in place.

Internal contributors with authorized access may coordinate through
their existing owning plan and the single internal coordination channel
([multi-agent lanes](multi-agent-lanes.md)). The public intake remains
available regardless of where those maintainers work. Do not invent a
second public feedback repository.
