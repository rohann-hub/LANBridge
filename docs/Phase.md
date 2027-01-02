# Delivery progress

## Phase 1 — Backend foundation

**Status: complete. Local tests and GitHub Actions passed.**

The repository starts on main. The review branch is devX/branch. The documents in this folder track the current implementation separately from the roadmap.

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

**Status: complete.** The [Foundation run](https://github.com/rohann-hub/LANBridge/actions/runs/53177110182) passed Docker startup, migrations, API health checks, formatting and the PostgreSQL suite. [PR #2](https://github.com/rohann-hub/LANBridge/pull/2) is for manual review.

| Milestone | Implementation and evidence |
| --- | --- |
| Identity | Argon2id hashes, email verification, signed access tokens and rotating refresh tokens. Tests cover wrong passwords, expired claims, competing refresh requests and immediate logout |
| Recovery | One-use reset codes revoke every session. Tests cover wrong purpose, expiry, replay, delivery failure and rate limits |
| Team access | Create, list and rename organizations. Invite, revoke, accept, list, change roles, transfer ownership and remove members. Tests cover cross-organization denial, mismatched emails, owner protection and access changes with existing tokens |
| Sites | Owners create sites, members list them. Duplicate names and invalid time zones are rejected |
| Database | Alembic 0002 adds users, logins, memberships, sites and tickets. Upgrade and downgrade preserve 0001 organization records. No automatic assignment of old records to new accounts |
| Verification | 21 PostgreSQL tests passed on Python 3.12. Ruff, actionlint, clean runtime install, Alembic check and a live Uvicorn registration-to-logout walkthrough passed |

The [manual checklist](ManualTesting.md) covers Swagger and Windows. Neon connection settings were tested without contacting a hosted Neon database. SMTP delivery was mocked. The file mailbox was exercised end to end. A live provider check remains environment-specific.

## Phase 3 — Monitoring agent

**Status: complete.** [PR #3](https://github.com/rohann-hub/LANBridge/pull/3) was merged by the maintainer.

[GitHub Actions](https://github.com/rohann-hub/LANBridge/actions/runs/53239791372) passed the Compose build, migration, health checks, real loopback ICMP check (three replies and zero loss) and all 35 tests. The first runner denied ping sockets. The successful run used an isolated loopback network with ping permission for the test group and an unprivileged agent. The run published the [agent wheel and SHA256SUMS](https://github.com/rohann-hub/LANBridge/actions/runs/53239791372/artifacts/18441349922).

The incoming Phase 2 commit included the Neon certificate bundle fix. All 21 existing tests passed before implementation. The [manual walkthrough](ManualTesting.md#phase-3) covers the new API and agent.

| Milestone | Implementation and validation |
| --- | --- |
| Pairing and heartbeat | Ten-minute, site-bound codes and revocable agent tokens. Tested a concurrent enrollment race, expiry, status changes, credential separation and revocation across restart |
| Inventory | Owners add, replace and archive devices. Tests cover site isolation, viewer restrictions, invalid addresses, duplicates, revision changes and the local allowlist |
| Collectors | Three ICMP echoes, median latency and loss, CPU, memory, disk and read-only SNMPv3 interface rates. Tested partial replies, missing permissions, counter resets and a real authenticated loopback SNMP exchange with controlled counters |
| Offline handling | SQLite identity, configuration and queue. Tests cover restart, bounded replay, size and age limits, retry timing, duplicate IDs, stale observations and malformed data |
| Packaging | Built and installed the wheel in a fresh environment. A Uvicorn smoke test registered an account, linked a site, paired the CLI, uploaded twice and confirmed rejection after revocation |
| Database | Alembic 0003 adds three ordinary PostgreSQL tables. Upgrade, downgrade and schema drift checks passed. The existing Neon TLS and migration tests remain in the suite |

Local evidence: **35 tests passed** against disposable PostgreSQL 16.2 with Python 3.12. Ruff and actionlint passed. The local sandbox denied ICMP sockets, so the agent reported collection unavailability. No hosted Neon account, physical SNMP device, Windows host or running systemd service was used.

Raw upload receipts enable reliable replay for this phase. Phase 4 builds time-series processing, retention and historical queries on these receipts. Alerting remains in Phase 6.

## Phase 4 — Metric storage and processing

**Status: complete.** [GitHub Actions](https://github.com/rohann-hub/LANBridge/actions/runs/53255629912) passed the Compose build and migration, health probes, agent packaging, loopback ICMP, all 41 PostgreSQL tests, Redis restart recovery and the six Phase 4 tests on a separate TimescaleDB instance.

The Phase 3 baseline passed all 35 tests before changes. See [manual checks](ManualTesting.md#phase-4) and [setup](Setup.md#phase-4-services). The agent and upload protocol stay at 0.3.0. The API moves to 0.4.0.

| Milestone | Implementation and evidence |
| --- | --- |
| Durable processing | Migration 0004 marks existing and new batches pending. A rollback, duplicate uploads, conflicting reuse, concurrent workers and an upgrade from 0003 were tested |
| History | Member-only raw, hourly, daily and weekly queries. Tested delayed uploads, UTC offsets, exclusive ends, unequal daily counts, missing readings, zero bandwidth, archived devices and invalid ranges |
| Isolation | Verified viewer access, rejected agent credentials, unrelated logins, wrong organizations and foreign device IDs |
| Cleanup | Automated expiry of processed raw data, hourly and daily totals. Tests preserve unprocessed batches and verify distinct retention windows |
| Recovery | Live Uvicorn, CLI, Redis 6.2.14, Celery and Beat in a disposable environment. Uploaded twice without a broker, recovered two samples, stopped Redis and uploaded a third, then recovered exactly three. Repeated with solo and two-process workers. Disabled unused gossip and mingle after a reconnect warning |
| Performance | Three concurrent consumers processed 5,001 synthetic observations with exact counts. A separate local run processed 1,000 batches of 64 checks across ten agents in 3.29 seconds, verifying 387,000 hourly metric contributions. EXPLAIN selected the pending index. These are local observations, not a capacity guarantee |

Local result on Python 3.12 and PostgreSQL 16.2: **41 passed**. Ruff lint, formatting, actionlint, clean runtime dependency check, Alembic upgrade, downgrade and schema drift checks passed. The normal migration uses no extensions. Neon connection settings were tested without accessing a hosted Neon database. Windows and hosted Neon remain manual environment checks.

**Swagger follow-up.** The history parameter now exposes one enum for all nine metrics. The previous split schema hid device options in Swagger UI. The new schema test failed before the fix. All 42 tests and Ruff passed after it. All nine options were selected successfully in Chromium with Swagger UI 5.36.0.

## Phase 5 — Live dashboard

**Implemented and tested locally.** The web client is version 0.5.0. The API remains 0.4.0 and the agent remains 0.3.0. Changes are confined to the frontend and documentation. See [setup](Setup.md#phase-5-frontend), [features](Feature.md#phase-5-dashboard) and [manual testing](ManualTesting.md#phase-5).

| Area | Evidence |
| --- | --- |
| Build and performance | Node 24 clean install, TypeScript, Prettier and Vite production build passed. The main JavaScript file measured 130.62 kB gzip, with separate workspace (28.57 kB) and plotting (165.27 kB) chunks. npm audit reported zero vulnerabilities |
| Frontend logic | 9 unit tests passed for gaps, missing readings, rate units, ranges, reachability, stale snapshots, single-use refresh, authorization and logout |
| End-to-end | 3 Chromium tests passed against the built preview, FastAPI, disposable PostgreSQL 16, Redis and Celery. Covered account recovery, two organizations, site isolation, pairing, inventory, viewer restrictions, all nine metrics and all five history ranges |
| Connectivity | Uploaded 104 generated observations with a gap through the agent API. Confirmed a visible break. An additional failed ping sample arrived during browser offline mode. On reconnect, the same metric showed 105 samples and the status became Unreachable |
| Accessibility | Seven axe scans using WCAG 2.0 and 2.1 A/AA tags found no violations on the tested views. Checked keyboard focus, Escape, reduced motion, data tables, light and dark themes and overflow at widths from 320 to 1440 pixels |
| Regression | All 42 existing backend tests passed on disposable PostgreSQL. No service, migration, workflow or environment file changed |

These results cover Linux Chromium with resized viewports and generated agent requests. Windows, other browser engines, physical mobile and SNMP devices, hosted Neon and assistive technology remain manual checks. Automated scans do not establish full WCAG conformance.

## Remaining milestones

All rows below are pending. Each phase requires implementation, updated documentation, tests and a recorded result before the next phase starts.

| Phase | Deliverable | Acceptance check |
| --- | --- | --- |
| 6 | Alerts and incidents | One outage and recovery produce one notification each |
| 7 | Topology | Saved links and live node status survive refresh |
| 8 | Anomaly detection | Compare against fixed rules on later labeled samples |
| 9 | Reports and hardening | Reconcile exports, exercise access controls, load and backup restoration |
| 10 | Deployment | Rehearse rollback and run the full lab workflow over HTTPS |
