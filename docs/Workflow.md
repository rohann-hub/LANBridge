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

## Planned end-to-end workflow

1. An owner verifies their account, creates an office site and pairs a Linux agent with a single-use code. The owner selects allowed devices and alert recipients.
2. Every 30 seconds the agent sends a heartbeat and tests connectivity. It sends results through an outbound encrypted connection. No inbound office port is required.
3. The service stores readings, updates charts and evaluates rules. The operator can inspect latency, loss and the time of the last successful check.
4. If a printer misses three consecutive valid checks while the agent is connected, open one incident and notify the team. Acknowledgement records who is investigating. Two successful checks close it and trigger recovery notification.
5. If the agent goes silent for 90 seconds, mark its devices Unknown and send one agent alert. On reconnect, send current readings first and replay history without generating old outage notifications.
6. A viewer reviews trends. An authorized operator exports reports with time range and data coverage. The owner can revoke agents and review access logs.

The public demo will use simulated devices and disabled outbound notifications. A successful ping confirms a network reply only. It cannot confirm that a printer can print.
