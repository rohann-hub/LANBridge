# Feature inventory

The current service supports operational checks and an organization table. Storing an organization is a first database milestone. Users cannot create or manage organizations through the API yet.

## Core features

| Feature | Behavior | Status |
| --- | --- | --- |
| Health checks | Separate a running web process from a working database and schema | Implemented, Phase 1 |
| Organization storage | Store a generated UUID, name and database timestamp | Implemented, Phase 1 |
| Accounts and permissions | Registration, login, logout, reset, refresh, teams, sites and owner/operator/viewer access | Planned, 2 |
| Agent lifecycle | Download, pair once, send heartbeats, revoke and reconnect | Planned, 3 |
| Device inventory | Add, edit or archive approved devices and assign checks | Planned, 3 |
| Connectivity | Every 30 seconds measure replies, delay and packet loss | Planned, 3 |
| Resource usage | Measure CPU, memory and disk on the agent host and bandwidth on supported SNMPv3 devices | Planned, 3 |
| Offline storage | Keep unsent batches in SQLite and replay them without duplicate readings | Planned, 3–4 |
| History | Store time-stamped metrics, aggregate by time range and expire old readings | Planned, 4 |
| Dashboard | Filter devices, review details and show live and historical graphs on mobile and desktop with light and dark themes | Planned, 5 |
| Alerts | Set thresholds, send email and Discord messages, suppress repeats and report recovery | Planned, 6 |
| Incidents | Record severity, acknowledge, investigate and close an incident on recovery | Planned, 6 |
| CSV | Download filtered readings for spreadsheet analysis | Planned, 9 |

## Advanced features

| Feature | Behavior | Status |
| --- | --- | --- |
| Distributed monitoring | Track agents across offices, isolate organizations and distinguish agent loss from device outages | Planned, 2–6 |
| Alert controls | Support cooldowns, maintenance windows and separate notification failures | Planned, 6 |
| Network map | Save explicit links, zoom, drag and inspect device status | Planned, 7 |
| Unusual activity | Score latency, loss, bandwidth and resource changes. Show evidence and collect operator feedback | Planned, 8 |
| Reliability analytics | Show coverage, uptime, peak usage, frequent failures, average delay, time to recovery and time between failures. Define health score weights before release | Planned, 9 |
| Reports and security | Scheduled PDFs, service targets, audit logs, rate limits, retention, backups and recovery | Planned, 9 |
| Operations | Automated releases, TLS, external health checks, isolated demo data and downloadable agent | Planned, 10 |
