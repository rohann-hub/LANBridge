# Operational workflow

## Available now

1. Follow [Setup](Setup.md) to supply credentials and start the database, migration and API.
2. Check liveness first. A failed request indicates a process, address or routing issue. Check the API logs.
3. Check readiness. A 503 indicates that the running process could not read the required table. Check the database health, credentials, migration exit status and role permissions.
4. Restore database access and retry readiness. Do not restart a healthy API just because the database is temporarily unavailable.
5. Stop the stack with `docker compose down`. The database remains in its named volume.

For schema changes, edit the model, generate an Alembic revision and inspect its upgrade and downgrade operations. Test against a disposable database. Back up important data and verify restoration before deploying changes. Revision 0001's downgrade drops the entire organization table.

## Account and organization operations

1. Register an email and password. Use the verification code to create the account. Register again if a pending code expires.
2. Sign in, keep both tokens private and use the access token to create a workspace. Refresh once per token and replace the saved pair together.
3. Create a site. Invite a verified email as operator or viewer. The recipient signs in with that address and accepts the invitation. Revoke pending invitations by email.
4. Change a member's role or remove them. To leave as owner, transfer ownership to another member first. The new owner may then remove the previous owner.
5. Log out the current or all sessions. A password reset ends every session. Reauthenticate after a reset.

[Run these steps in Swagger](ManualTesting.md). Revision 0002 adds account data. Downgrading to 0001 removes all Phase 2 tables, including credentials and site records. Restore a backup if those records are needed.

## Monitoring operations

1. Pair the agent and add an approved target using [ManualTesting](ManualTesting.md#phase-3). The agent keeps its identity and config beside agent.toml. Use one process per state directory.
2. In run mode a cycle starts about every 30 seconds. The agent sends a heartbeat, refreshes changed configuration, checks targets and saves a timestamped batch before upload. Interface counters are sampled about every 60 seconds. The first reading establishes a baseline. Throughput is eight times the change in octets divided by elapsed seconds. A counter reset or discontinuity starts a new baseline.
3. When disconnected, the agent continues on its last valid configuration. It retries with jittered exponential delay up to five minutes and respects numeric Retry-After seconds. The queue drops oldest entries after 24 hours or 100 MB of payload. SQLite file overhead is separate. Lost entries increment the dropped counter.
4. After reconnect the newest reading goes first, followed by up to five older batches each cycle. Confirmed uploads leave the queue. A repeated ID with identical contents is safe. Permanent HTTP 409, 413 or 422 responses are logged and counted as drops. Correct the clock or device configuration before retrying if drops increase.
5. A silent heartbeat after 90 seconds means the agent has stopped reporting. Check its machine and connection before inspecting a device. A stale sample is historical evidence only. An offline agent cannot learn of revocation until it reconnects. Stop it locally for immediate shutdown.
6. For retirement revoke the credential, stop the service and remove the local credential file only after deciding what to do with pending data. Revocation disables future uploads. Re-pair in a fresh directory. Downgrading to 0002 drops the agent tables and readings, so back up data first.

## Planned end-to-end workflow

1. An owner verifies their account, creates an office site and pairs a Linux agent with a single-use code. The owner selects allowed devices and alert recipients.
2. Every 30 seconds the agent sends a heartbeat and tests connectivity. It sends results through an outbound encrypted connection. No inbound office port is required.
3. The service stores readings, updates charts and evaluates rules. The operator can inspect latency, loss and the time of the last successful check.
4. If a printer misses three consecutive valid checks while the agent is connected, open one incident and notify the team. Acknowledgement records who is investigating. Two successful checks close it and trigger recovery notification.
5. If the agent goes silent for 90 seconds, mark its devices Unknown and send one agent alert. On reconnect, send current readings first and replay history without generating old outage notifications.
6. A viewer reviews trends. An authorized operator exports reports with time range and data coverage. The owner can revoke agents and review access logs.

The public demo will use simulated devices and disabled outbound notifications. A successful ping confirms a network reply only. It cannot confirm that a printer can print.

## Phase 4 operations

1. Back up the database. Run revision 0004 before starting the new API or workers. Check [retention settings](Setup.md#phase-4-services) before enabling the scheduler. Old Phase 3 rows enter the same work list as new uploads.
2. Start Redis, one Beat scheduler and at least one Celery worker. A processing trigger runs every 10 seconds. One task handles at most ten transactions of 100 batches. More workers can process separate pending rows. Check the number and age of pending rows during backfill.
3. Read raw history immediately. Compare the same metric and aligned interval with its summary after the worker catches up. A delayed upload updates old intervals. Treat gaps and nulls as missing measurements.
4. If Redis, Beat or the worker stops, latest and raw requests continue while summaries lag. Restore the failed service. A fresh trigger recovers work even after a broker data loss. Transient database errors retry with backoff. Repeated failures need investigation. Check logs for `metrics.process` and `metrics.expire`, migration state, disk capacity and database reachability. Never flip flags manually to clear a backlog.
5. Every 30 seconds the cleanup task selects up to 5,000 eligible rows per tier. It skips locked rows and unprocessed raw data. Expiry uses observation time and retains the partial cutoff hour/day. Monitor backlog and disk usage during outages. Large backfills may take multiple sweeps.
6. Stop Beat and workers before a rollback. Revision 0003 retains surviving raw batches but removes all summary history. Restore the pre-release backup to recover expired readings or older summaries. Restore the matching application version too.

Read-only operational check for the database administrator

```sql
SELECT count(*) AS pending, min(received_at) AS oldest_pending
FROM agent_batches WHERE NOT processed;
```

A quiet, healthy installation drains to zero. On a busy server verify that the oldest pending time advances. Readiness checks database access and schema only. Check the worker and scheduler separately.

## Phase 5 dashboard workflow

1. Sign in with a verified account. Select a workspace, create one or use an invitation code for that email. Owners can manage roles and sites under **Organization**.
2. For a new site, choose **Agents → Pair agent**. Keep the dialog open until you have used the private code with the CLI. A paired computer can run without the browser. Existing Phase 3 agents need no new code.
3. Use **Overview** to select a site and agent. Owners can add an authorized device. The agent still enforces its local allowlist. Wait for a fresh upload after changing configuration.
4. Choose a host card or open a device row. Switch metrics, time ranges and the table view. Full, partial and zero replies correspond to Reachable, Partial loss and Unreachable. Errors, missing checks, stale samples, inactive agents and old configuration revisions give Unknown. A zero reading remains zero.
5. After a network interruption, the active view reloads on reconnect. Use **Refresh readings** to retry earlier. If summaries lag behind raw data, check the Phase 4 worker and scheduler. Use **Sign out** to revoke the session. Closing the tab alone discards the in-memory tokens without calling the logout API.
