# Security

What Sentinel-IR defends against, how, and what it does not cover. Each defence names the test
that proves it, so a claim here cannot outlive the code.

## Who might attack it

- A visitor to the public demo who wants to break it, spend its AI allowance, or see other visitors' work.
- Somebody guessing passwords at the login route.
- A signed-in guest or analyst trying to do more than their role allows.
- Somebody who reaches a service directly instead of through the gateway.

## The public demo

| Threat | Defence | Test |
|---|---|---|
| Running scripts or stopping containers from the page | Public mode never registers those routes | `console/tests/test_public_mode.py` compares every served route with an approved list |
| Reading or clearing another visitor's alerts | Each visitor has a separate workspace behind a random `HttpOnly` cookie | same file |
| Filling the server's memory | At most 500 workspaces, the oldest dropped first; request bodies limited to 32 KB | same file |
| Spending the AI allowance | A limit per visitor and per day, after which templates answer | same file |
| Injected script | Every value is escaped, and the content security policy allows only the site's own files | same file, `console/tests/test_fonts.py` |
| Starting with a published password | The server refuses to start | same file |
| Changing the graph through a question | Questions only choose one of six fixed queries, with bound parameters, in a read-only session | `rag/tests/`, `kg/cypher/tests/test_live_queries.py` |

## The services

| Threat | Defence | Test |
|---|---|---|
| Calling a service directly, around the gateway | Every service verifies the token itself | `tests/integration/test_security_boundaries.py` |
| Doing more than a role allows | One permission table, `libs/common/permissions.py`, checked in every route | `services/*/tests/test_*_permissions.py` |
| Reporting an incident in somebody else's name | The reporter comes from the token, never from the request | `test_incident_permissions.py` |
| Hiding behind an invented address | Only the gateway's word is taken for the caller's address | `test_security_boundaries.py` |
| Guessing passwords | 20 sign-in attempts a minute for each address, bcrypt, and a detection rule | `test_security_boundaries.py`, `soc/rules/` |
| Learning which usernames exist from response times | An unknown user costs one password check too | `test_auth_service.py` |
| Locking everybody out by using up the rate limit | Limits count per address | `test_security_boundaries.py` |
| Feeding false events to the detection | `soc-service` accepts events only with a secret shared by Kong and the services | `services/soc-service/tests/` |
| Slowing the system by attacking its watcher | Events are sent in the background, with a limited queue. Losing `soc-service` delays no request | `tests/integration/test_detection.py` |
| Known holes in packages, committed secrets | `pip-audit` and `gitleaks` on every change | `.github/workflows/ci.yml` |

Public IP addresses are shortened before they are logged (`203.0.113.9` becomes `203.0.113.0`).

## Not covered

- **Traffic between containers is not encrypted.** The stack is meant to run on one machine.
- **Tokens cannot be withdrawn.** A signed-out token works until it expires.
- **All services share one signing key**, so a service that is taken over could issue tokens.
- **There is no account lockout and no second factor.** The rate limit slows guessing from one
  address, not from many.
- **Rate-limit counters live in memory**, so a gateway restart clears them.
- **A visitor who deletes the cookie** gets a new workspace. Visitors without one share a single AI
  allowance, and the daily limit applies to everybody.
- **Logs and stored events have no automatic expiry yet.** Usernames typed at a failed login are kept in them.
- **All services share one secret for sending events**, so a service that is taken over could invent events.
- **Events can be lost.** They wait in memory, so a service that crashes, or loses `soc-service` for long,
  drops some. Dropped ones are counted, and the log still has them.
- **The whole stack is not on the internet.** Only the console's public mode is built for that.

## Reporting a problem

Please open an issue asking for a private contact, without the details of the problem.
