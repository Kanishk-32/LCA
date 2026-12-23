# Security policy

## Scope

EcoLens is a life cycle assessment engine and web app. Its attack surface is the
HTTP API (`src/ecolens/api`, `api/index.py`) and the database importers
(`src/ecolens/databases`). Reports that matter most:

* server-side request forgery through a database URL or redirect;
* a route that mutates the shared database store without a guard;
* arbitrary file read or write through a project, archive or CSV import;
* denial of service that a single request can trigger (memory, CPU, disk);
* leaked credentials (the agent's LLM key is server-side only);
* cross-site scripting in the app or the static pages.

## Reporting a vulnerability

Please do **not** open a public issue for a security problem. Email the
maintainer at the address on the GitHub profile of
[@Kanishk-32](https://github.com/Kanishk-32) with:

* what you found and where (route, file, or page);
* the smallest request or file that reproduces it;
* the impact you believe it has;
* whether you would like to be credited.

You can expect an acknowledgement within 7 days and a decision on the fix within
30 days. If the report is valid, the fix ships in the next release and the
advisory is published with it, crediting you unless you prefer otherwise.

## Supported versions

| Version | Supported |
|---|---|
| 2.1.x | Yes |
| 2.0.x | Security fixes only |
| < 2.0 | No |

## Deploying safely

A hosted deployment must set `ECOLENS_HOSTED_MODE=1`, which disables every route
that writes to the shared database store. Rate limiting, the request body cap
and the agent's daily budget are documented in
[docs/configuration.md](docs/configuration.md); the operational response to abuse
is in [docs/RUNBOOK.md](docs/RUNBOOK.md).

The agent's LLM key (`ECOLENS_AGENT_API_KEY`) is read server-side only. It is
never sent to the browser or embedded in the built frontend.

## What is not a vulnerability

* The default `ECOLENS_AGENT_PROVIDER=none`: no LLM is called.
* `ECOLENS_HOSTED_MODE=0` allowing uploads: that is the documented local and
  desktop behaviour. On a shared host it is a misconfiguration, and the fix is
  to set the flag, not to report it.
* Calculation results themselves: scientific disagreements belong in an issue
  about method or data, with a source to compare against.
