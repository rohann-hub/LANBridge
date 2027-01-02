# Feature inventory

The API supports verified accounts and multiple organizations. Follow the [manual guide](ManualTesting.md) to test the API and the [Phase 5 dashboard](ManualTesting.md#phase-5).

| Action | Owner | Operator | Viewer |
| --- | --- | --- | --- |
| Read organization and sites | Yes | Yes | Yes |
| List agents, active devices, latest readings and history | Yes | Yes | Yes |
| Pair or revoke agents and edit inventory | Yes | No | No |
| Rename organization or add a site | Yes | No | No |
| Invite, list and manage members | Yes | No | No |
| Transfer ownership to another member | Yes | No | No |

Each signed-in account can create an organization. Accepting a matching invitation adds one membership. Operators and viewers currently share read permissions. Incident response and export permissions arrive with those features.

## Phase 5 dashboard

- Register and verify by email, sign in, recover a password or end one or all sessions. The workspace switcher follows the signed-in account.
- Create or join an organization. Owners can rename it, create sites, invite members, cancel invitations, change roles, remove members and transfer ownership.
- Filter by site and agent. See heartbeat state, last contact, agent version, queued uploads and dropped batches. Owners can generate a pairing code or revoke an agent.
- Compare CPU, memory, disk usage and reachable device count. Search device names or IPs, select a reachability state and open a device for latency, loss, replies and SNMP status. Owners can add, edit and archive devices.
- Explore all nine metrics as charts or timestamped tables. Switch between light and dark themes. Live views refresh while visible, resynchronize on reconnect and leave missing readings blank. See [history ranges](API.md#dashboard-requests).

## Core features

| Feature | Behavior | Status |
| --- | --- | --- |
| Health checks | Separate a running web process from a working database and schema | Implemented, Phase 1 |
| Organization storage | Store a generated UUID, name and database timestamp | Implemented, Phase 1 |
| Accounts and permissions | Verification, login, logout, reset, refresh, invitations, teams, sites and ownership transfer | Implemented, 2 |
| Agent lifecycle | Download, pair once, send heartbeats, revoke and reconnect | Implemented, 3 |
| Device inventory | Add, edit or archive approved devices and assign checks | Implemented, 3 |
| Connectivity | Every 30 seconds measure replies, delay and packet loss | Implemented, 3 |
| Resource usage | Measure CPU, memory and disk on the agent host and bandwidth on supported SNMPv3 devices | Implemented, 3 |
| Offline storage | Keep unsent batches in SQLite and replay them without duplicate readings | Implemented, 3 |
| History | Read raw data immediately. Query sample-weighted hourly, daily and weekly means by agent and device, including archived devices | Implemented, 4 |
| Background processing | Celery processes pending batches in PostgreSQL. Retries and concurrent workers count each batch once | Implemented, 4 |
| Retention | Expire processed readings after 30 days and summaries after 12 or 24 months by default | Implemented, 4 |
| Dashboard | Filter devices, review details and show live and historical graphs on mobile and desktop with light and dark themes | Implemented, 5 |
| Alerts | Set thresholds, send email and Discord messages, suppress repeats and report recovery | Planned, 6 |
| Incidents | Record severity, acknowledge, investigate and close an incident on recovery | Planned, 6 |
| CSV | Download filtered readings for spreadsheet analysis | Planned, 9 |

An agent monitors up to 64 individually approved private IPv4 addresses or the local 127.0.0.1 test address. The local allowlist and the owner inventory must agree. All devices use ICMP. Specifying an interface index also enables SNMPv3 when local credentials are present. CPU, memory and disk describe the agent computer only.

## Advanced features

| Feature | Behavior | Status |
| --- | --- | --- |
| Distributed monitoring | Track agents across offices, isolate organizations and distinguish agent loss from device outages | Agent health implemented, alerts pending |
| Alert controls | Support cooldowns, maintenance windows and separate notification failures | Planned, 6 |
| Network map | Save explicit links, zoom, drag and inspect device status | Planned, 7 |
| Unusual activity | Score latency, loss, bandwidth and resource changes. Show evidence and collect operator feedback | Planned, 8 |
| Reliability analytics | Show coverage, uptime, peak usage, frequent failures, average delay, time to recovery and time between failures. Define health score weights before release | Planned, 9 |
| Reports and security | Scheduled PDFs, service targets, audit logs, rate limits, audit retention, backups and recovery | Planned, 9 |
| Operations | Automated releases, TLS, external health checks, isolated demo data and downloadable agent | Planned, 10 |
