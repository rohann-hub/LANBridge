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
