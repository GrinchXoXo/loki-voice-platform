# ADR-0006: Tag every request with the client product

- Status: accepted

## Context
The same accounts and minutes are used from the Android app, the OBS plugin, the desktop engine and the web.
The business needs to know which product brings in revenue.

## Decision
Clients send `X-Loki-Client`. An ASGI middleware stores it in a context variable; ORM column defaults on
`users.signup_client`, `sessions.client` and `payments.client` read it, so no endpoint code changes. Unknown or
missing → NULL, reported as the phone app (the only client that predates the header).

## Consequences
Admin analytics split users, minutes and revenue by product. Metrics carry a `client` label.
