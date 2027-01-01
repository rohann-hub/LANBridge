# Delivery progress

## Phase 1 — Backend foundation

**Status: complete. Local tests and GitHub Actions passed.**

The repository starts on main. The review branch is devX/branch. The six documents in this folder track the current implementation separately from the roadmap.

| Task | Implementation | Evidence |
| --- | --- | --- |
| Project and environment | Python 3.12 virtual environment, pinned runtime and development dependencies, ignored secrets and caches | Installed dev.txt in a fresh environment and ran Ruff |
| API | FastAPI application factory with separate process and database probes | Real Uvicorn HTTP requests returned 200 for both probes and the OpenAPI document |
| Storage | PostgreSQL 16, SQLAlchemy organization model and Alembic revision 0001 | Insert and read, reject blank names, upgrade twice, check model drift, downgrade and restore |
| Configuration | Validated database settings, masked password and bounded database timeouts | Six invalid settings cases |
| Failure handling | Readiness returns 503 and logs the exception type without exposing connection details | Missing table and unreachable database tests |
| Containers | PostgreSQL volume, one-shot migrations, non-root API and health checks | Compose configuration validated locally. Build, startup, migration and HTTP probes passed in [Foundation run #2](https://github.com/rohann-hub/LANBridge/actions/runs/53171773920) |

Local result on Python 3.12 and PostgreSQL 16.2: **9 passed**, Ruff lint and formatting passed, Alembic reported no pending model changes. The [setup guide](Setup.md) explains how to repeat these checks.
A separate clean runtime install passed dependency checks and served readiness with PostgreSQL password authentication. Invalid credentials were rejected. The workflow passed actionlint and Compose rejected missing configuration.

[PR #1](https://github.com/rohann-hub/LANBridge/pull/1) contains the implementation for manual review. No automatic merge is requested.

## Phase 2 — Accounts and organizations

**Status: complete.** The [Foundation run](https://github.com/rohann-hub/LANBridge/actions/runs/53177110182) passed Docker startup, migrations, API health checks, formatting and the PostgreSQL suite. [PR #2](https://github.com/rohann-hub/LANBridge/pull/2) is for manual review.**

| Milestone | Implementation and evidence |
| --- | --- |
| Identity | Argon2id hashes, email verification, signed access tokens and rotating refresh tokens. Tests cover wrong passwords, expired claims, competing refresh requests and immediate logout |
| Recovery | One-use reset codes revoke every session. Tests cover wrong purpose, expiry, replay, delivery failure and rate limits |
| Team access | Create, list and rename organizations. Invite, revoke, accept, list, change roles, transfer ownership and remove members. Tests cover cross-organization denial, mismatched emails, owner protection and access changes with existing tokens |
| Sites | Owners create sites, members list them. Duplicate names and invalid time zones are rejected |
| Database | Alembic 0002 adds users, logins, memberships, sites and tickets. Upgrade and downgrade preserve 0001 organization records. No automatic assignment of old records to new accounts |
| Verification | 21 PostgreSQL tests passed on Python 3.12. Ruff, actionlint, clean runtime install, Alembic check and a live Uvicorn registration-to-logout walkthrough passed |

The [manual checklist](ManualTesting.md) covers Swagger and Windows. Neon connection settings were tested without contacting a hosted Neon database. SMTP delivery was mocked. The file mailbox was exercised end to end. A live provider check remains environment-specific.

## Remaining milestones

All rows below are pending. Each phase requires implementation, updated documentation, tests and a recorded result before the next phase starts.

| Phase | Deliverable | Acceptance check |
| --- | --- | --- |
| 3 | Pairing and local checks | Pair once, collect real readings and recover after disconnection |
| 4 | Metric storage and processing | Repeated batches store once and history matches timestamps |
| 5 | Live dashboard | Charts recover after reconnect and missing readings stay visible as gaps |
| 6 | Alerts and incidents | One outage and recovery produce one notification each |
| 7 | Topology | Saved links and live node status survive refresh |
| 8 | Anomaly detection | Compare against fixed rules on later labeled samples |
| 9 | Reports and hardening | Reconcile exports, exercise access controls, load and backup restoration |
| 10 | Deployment | Rehearse rollback and run the full lab workflow over HTTPS |
