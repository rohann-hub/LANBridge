# Manual testing

[Phase 3 agent](#phase-3) · [Phase 4 history](#phase-4) · [Phase 5 dashboard](#phase-5)

## Phase 2

Use two disposable accounts and a development database. Keep your existing .env. Do not replace it with the template. Use the [setup guide](Setup.md) for first-time installation or Neon.

## Upgrade from Phase 1 on Windows

From the repository root, with the existing virtual environment available, open PowerShell.

```powershell
git switch devX/branch
git pull --ff-only origin devX/branch
cd backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r dev.txt
python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the generated value into LANBRIDGE_JWT_SECRET in the root .env. Set LANBRIDGE_OUTBOX=.outbox for local testing only. Keep the database settings. If using Neon, confirm the direct migration host points to the same development database. Back up any data you need before migrating.

```powershell
alembic upgrade head
alembic check
uvicorn app.main:create_app --factory --reload
```

## Swagger walkthrough

Open http://127.0.0.1:8000/docs. Expand a route, click **Try it out**, enter the values, then **Execute**. The examples below use the local mailbox. For Docker, follow Setup to read it inside the container.

1. **Create Alice.** Under Accounts, POST /register with `{"email":"alice@example.com","password":"first-local-password"}`. Expect 202. Open the latest .eml in backend/.outbox as text. Copy only the code line. POST /verify with `{"code":"paste-code"}`. Expect 201. Reuse the code and expect 400.
2. **Sign in.** POST /login with the same email and password. Save both tokens privately. Click **Authorize**, paste only access_token and confirm. GET /me should return Alice's id.
3. **Create a team.** POST /api/v1/organizations with `{"name":"Office"}`. Save the returned id. POST /{organization_id}/sites with `{"name":"HQ","timezone":"Asia/Kolkata"}`. Expect 201. Invite Bob via POST /{organization_id}/invitations with `{"email":"bob@example.com","role":"viewer"}`. Save the invite code separately.
4. **Check isolation.** In a private browser window, repeat steps 1–2 for Bob using his own verification code. Before accepting, Bob gets 404 when reading Alice's organization by id. Use POST /organizations/accept with the invite code. Bob now gets 200 listing sites and 403 creating one. Alice can change Bob's role, transfer ownership or remove him. After removal, Bob should get 404 again.
5. **Check rotation.** POST /refresh with Alice's refresh_token. Expect 200 and a new pair. Reuse the original refresh token and expect 401. Authorize with the new access token. Execute POST /logout and retry GET /me. Expect 401. The Swagger Logout button alone only clears the browser's credentials.
6. **Check recovery.** Sign in again. POST /forgot-password with Alice's email. Read the reset message and POST /reset-password with the code and a new password. Expect 204. The old access token and password should fail. The new password should work.

Delete test messages when finished. Never paste passwords or tokens in an issue or PR.

## Phase 3

Use the existing Phase 2 account, organization and site. Test with your own computer first. The two terminals below start in the repository root. Preserve your .env. Check that Neon points to a development branch before migrating.

### 1. Start the backend in PowerShell

```powershell
git switch devX/branch
git pull --ff-only origin devX/branch
cd backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r dev.txt ../agent
alembic upgrade head
alembic check
uvicorn app.main:create_app --factory --reload
```

### 2. Create a pairing code

Open http://127.0.0.1:8000/docs. Log in, click **Authorize** and paste only the access token. Find your IDs with GET /api/v1/organizations and GET /api/v1/organizations/{organization_id}/sites. Use an organization where you are owner.

In **Monitoring**, POST /api/v1/organizations/{organization_id}/sites/{site_id}/pairings with `{"name":"Office PC"}`. Save agent_id and code. Do not execute /agent/enroll yourself. The CLI will use the code once within ten minutes.

### 3. Pair in a second PowerShell terminal

```powershell
.\backend\.venv\Scripts\Activate.ps1
cd agent
Copy-Item example.toml agent.toml
lanbridge-agent pair
```

Copy the example only on first setup. Paste the code at the hidden prompt. The printed agent ID should match Swagger. The local SQLite file holds the credential. Never share it.

### 4. Add a test device

POST /api/v1/organizations/{organization_id}/agents/{agent_id}/devices with `{"name":"My PC","address":"127.0.0.1","interface":null}`. Expect 201. The default local allowlist permits only this address.

Run `lanbridge-agent once` in the second terminal. In Swagger check GET /api/v1/organizations/{organization_id}/agents and GET /api/v1/organizations/{organization_id}/agents/{agent_id}/latest. Expect online, three replies on a working loopback socket, latency in milliseconds, loss as a percentage and host usage. Heartbeat details describe the previous cycle. Use `lanbridge-agent run` for ongoing updates. Ctrl+C stops it.

### 5. Check failure and recovery

- **Permissions** — if error is icmp_unavailable, confirm the OS allows echo sockets for this account. If not_allowed, check agent.toml and restart the agent. Neither means the target is down.
- **Disconnection** — after a successful cycle, stop the local API and leave the agent running for two cycles. Restart the API. Allow up to five minutes for retry. Check that queued falls to zero on a subsequent heartbeat and latest shows a current time.
- **SNMPv3** — optionally use an authorized lab device with read-only SHA-256 and AES-128 credentials. Add its private IP to allow and fill the matching local snmp section from example.toml. In Swagger use its actual interface index. Restart run mode. Check the first baseline, then inspect latest just after the next interface poll, about one minute later. Intervening ICMP-only polls omit rates.
- **Revoke last** — on a disposable agent, POST the agent's /revoke route. Expect 204. The running agent stops at the next authenticated request. Starting it again with the same state must fail. Use a fresh directory and pairing code for a new agent.

## Phase 4

Use a development database. Back it up before migrating or starting cleanup. For an existing Phase 3 Windows installation use your original paired agent, never a revoked test agent. Keep the current .env, agent.toml and agent.sqlite3. Stop old processes first. Start each terminal in the repository root, the directory containing both backend and agent. If using full Compose, start the stack from Setup and skip terminals 1 to 3 below.

**1. API and local broker.** Start Docker Desktop in Linux container mode. These commands keep the native API on its existing database, including Neon. Only Redis runs in Docker. If you already have a dedicated local Redis instance, omit docker run.

```powershell
git switch devX/branch
git pull --ff-only origin devX/branch
docker run -d --name lanbridge-redis -p 127.0.0.1:6379:6379 redis:7-alpine
Set-Location backend
.\.venv\Scripts\Activate.ps1
python -m pip install -r dev.txt ..\agent
alembic upgrade head
alembic check
uvicorn app.main:create_app --factory --reload
```

Expect revision 0004, no new upgrade operations and 200 at http://127.0.0.1:8000/health/ready. On a later run use `docker start lanbridge-redis` instead of creating the container again.

**2. Worker.** In a second PowerShell terminal run the solo worker for local testing.

```powershell
Set-Location backend
.\.venv\Scripts\Activate.ps1
celery -A app.worker worker --pool=solo --without-mingle --without-gossip --loglevel=INFO
```

**3. Scheduler.** In a third terminal start one Beat instance. Look for metrics.process about every 10 seconds and metrics.expire about every 30 seconds. The worker should log successful tasks.

```powershell
Set-Location backend
.\.venv\Scripts\Activate.ps1
celery -A app.worker beat --loglevel=INFO
```

**4. Original agent.** In a fourth terminal start the existing paired agent. If it has never been paired, follow [Phase 3](#phase-3) first.

```powershell
.\backend\.venv\Scripts\Activate.ps1
Set-Location agent
lanbridge-agent run
```

**5. Swagger.** At http://127.0.0.1:8000/docs log in using POST /api/v1/auth/login. Click Authorize and paste only access_token. Find organization_id from GET /api/v1/organizations, agent_id from the organization's /agents and device_id from that agent's /devices. Wait for two agent cycles, about a minute. Open GET /api/v1/organizations/{organization_id}/agents/{agent_id}/history, choose Try it out, fill the two IDs and execute these cases.

| Test | Inputs | Expected |
| --- | --- | --- |
| Raw | cpu_pct, raw, leave device_id and dates blank | 200, recent observations with samples 1. Compare the newest value to /latest |
| Summaries | Repeat with hour, day and week | 200, UTC bucket starts with averages and counts after processing. Allow extra time for old batches |
| Device | latency_ms, raw and the device ID | 200, delay in milliseconds or null if no reply. With no SNMP setup, in_bps should be null |
| Packet loss | loss_pct, raw and the device ID | 200, percentage from 0 to 100 or null if no check ran |
| Validation | loss_pct without device_id or cpu_pct with a device ID | 422 |
| Isolation | Another account outside this organization, then sign out of Swagger | 404 with the unrelated login, 401 without a token |
| Empty range | Raw, a one-hour interval before agent enrollment, both timestamps ending in Z | 200 and [] |

The metric dropdown should list three host and six device metrics. If only host metrics appear after upgrading, restart the API, refresh /docs with Ctrl+F5 and authorize again.

**6. Recovery.** In a spare terminal run `docker stop lanbridge-redis` for the dedicated test broker. Keep the agent and API running. Wait for another observation. Raw time should advance while summary counts stop. Run `docker start lanbridge-redis`. With full Compose use `docker compose stop redis` and `docker compose start redis` instead. The worker should reconnect and summaries catch up. A 401 in Swagger means you should sign in again and replace the token. Do not re-pair the agent.

For a precise check, stop the agent after a successful upload, wait for zero pending rows using [Workflow](Workflow.md#phase-4-operations) and compare CPU raw row count to the sum of hourly sample counts for the same completed, UTC-aligned hour. Repeating the read should not change counts.

**7. Automated edge cases.** Only with a separate disposable local PostgreSQL server and CREATEDB, run `python -m pytest tests/test_metrics.py -v` in the activated backend environment. Expect seven passing tests covering replay, rollback, isolation, missing values, retention, upgrade and concurrent processing. Do not run this suite against Neon. To stop manual testing press Ctrl+C in the agent, Beat, worker and API terminals, then stop the test Redis container. Pairing persists.

## Phase 5

**1. Start the existing services.** Use the [Phase 4 steps 1–4](#phase-4) for the API, Redis, worker, Beat and a paired agent. Keep the current database and agent configuration. If the existing local Redis container is stopped, run `docker start lanbridge-redis`. Check [API readiness](http://127.0.0.1:8000/health/ready) for `ready`. No additional migration is needed.

**2. Start the dashboard.** With Node.js 24 in a separate PowerShell terminal, run from the repository root.

```powershell
Set-Location frontend
npm ci
npm test
npm run build
npm run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

Expect passing unit tests and a completed build. Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Sign in with your existing verified account. To test onboarding instead, create a test account, verify it with the mailbox code, create an organization, add a site and pair a fresh test agent under **Agents**. Keep the code dialog open until the CLI accepts it. Never overwrite an existing agent configuration for this test.

**3. Check the following cases.** Use a disposable workspace for changes.

| Test | Expected result |
| --- | --- |
| Select the workspace, site and online agent. Wait one or two agent cycles | CPU, memory and disk reflect the host. Compare with the latest API sample. A silent agent shows unavailable values |
| Click a resource card, choose 1h, 24h, 7d, 30d and 1y, then switch to table view | Raw, hourly, daily and weekly data match the same history range. Summaries may take a worker cycle. Times display locally |
| Search Devices by name or IP, change status filters and open a row | Only matching devices appear. Check latency, loss, packets sent, replies and interface rates. Missing SNMP values remain unavailable. Zero loss displays as 0% |
| In browser DevTools set Network to Offline, keep the agent running and wait for another upload. Restore the network without reloading | The offline notice clears, the selected metric stays active and new timestamps appear. To test gaps separately, stop the test agent for two cycles and restart it. The line breaks over missed readings |
| Add an invalid address, correct it to an unused allowed address, then edit and archive the test device | An invalid field shows an error. Valid edits refresh inventory. The archived row disappears. Viewer and operator accounts have no write controls in that workspace |
| Toggle theme, resize to 360 px, navigate with Tab and Enter and dismiss a dialog with Escape | The chart fits, the mobile navigation stays usable and focus returns to the trigger. Check reduced motion and use the data table for exact values |
| Sign out and reload | The sign-in form appears. Theme persists. Reloading an active page also requires sign-in because credentials are in memory |

**4. Finish.** Press Ctrl+C in the Vite terminal. Stop any Phase 4 processes you started for this test as described above. See [automated browser tests](Setup.md#browser-integration-tests) for the disposable integration suite.
