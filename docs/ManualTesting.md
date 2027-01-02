# Manually test Phase 2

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
