# Install and run LANBridge

Use the repository root unless a step says otherwise. Choose Compose for a local deployment or native Python for development. Upgrading from Phase 1? Follow [ManualTesting](ManualTesting.md). Keep the service private during testing.

## Phase 2 configuration

Keep credentials in the root .env file. Generate a separate random signing secret with `python -c "import secrets; print(secrets.token_hex(32))"`. Set LANBRIDGE_JWT_SECRET to the result. Use the same secret across API workers. A missing key or one shorter than 32 characters prevents startup. Never commit it.

Choose one mail delivery mode.

- **Private development** — set LANBRIDGE_OUTBOX=.outbox. Native runs from backend write .eml files to backend/.outbox. With Compose use `docker compose exec api sh -c 'ls -t /tmp/lanbridge-mail'` and then `docker compose exec api cat /tmp/lanbridge-mail/FILE.eml` with the desired filename. Treat codes as secrets. Never use the file mailbox for shared or public deployments.
- **SMTP** — remove LANBRIDGE_OUTBOX, which takes precedence. Set LANBRIDGE_SMTP_HOST, LANBRIDGE_SMTP_PORT (587 by default) and LANBRIDGE_SENDER. Set LANBRIDGE_SMTP_USER and LANBRIDGE_SMTP_PASSWORD together for authenticated delivery. The server must support STARTTLS. Registration and password recovery respond before sending. If messages are missing, check API logs and request another code after fixing configuration.

## Neon PostgreSQL

Use Option B below with a development database. Keep the existing Phase 1 split fields. Copy the database name, user and raw password from Neon. For POSTGRES_HOST use the pooled hostname alone, without a URL prefix, port or path. Set POSTGRES_DIRECT_HOST to the corresponding unpooled hostname for migrations. Alternatively use the direct hostname for both. Both must point to the same Neon branch and database.

For .neon.tech hosts the driver requires verified TLS (`verify-full`) using the bundled `certifi` CA certificates (or `POSTGRES_SSLROOTCERT` if set), channel binding and no automatic prepared statements. The application omits local startup options on Neon. See [Neon's pooling guide](https://neon.com/docs/connect/connection-pooling). No extension, superuser role or database creation is required to run the application. The migration role needs schema privileges.

Use a separate local test environment for pytest. Do not run the disposable-database suite against Neon. Compose runs its own local PostgreSQL instance, regardless of POSTGRES_HOST. Use a separate local .env with development credentials for Compose.

## Option A — Docker Compose

Install Docker with Compose v2. Copy the template once. On Windows PowerShell use `Copy-Item .env.example .env`. On Linux or macOS use `cp .env.example .env`. Set the signing secret and mail mode described above. Set POSTGRES_PASSWORD in .env to a fresh random value before startup. For example, generate one with `python -c "import secrets; print(secrets.token_hex(24))"`. Never commit .env.

```sh
docker compose config -q
docker compose up --build --wait --wait-timeout 120
docker compose ps -a
docker compose logs migrate api
```

Expect db and api to be healthy and migrate to exit with code 0. Open [readiness](http://127.0.0.1:8000/health/ready) and [interactive docs](http://127.0.0.1:8000/docs). Stop with `docker compose down`. Avoid the volume removal option for any database you need to keep.

PostgreSQL initializes credentials only on an empty volume. Changing .env alone does not rotate an existing password. Update the database role and the settings together. The development stack shares the initial database account. Use separate least-privilege application and migration accounts before production.

## Option B — Native Python

Install Python 3.12 and PostgreSQL 16. Create a dedicated local database and a role that owns it. Set the root .env values to match. The Compose database has no host port, so these commands expect a separately accessible development database.

| Variable | Meaning |
| --- | --- |
| POSTGRES_DB | Required database name |
| POSTGRES_USER | Required login role |
| POSTGRES_PASSWORD | Required password |
| POSTGRES_HOST | Native default 127.0.0.1. Compose uses db |
| POSTGRES_PORT | Native default 5432. Compose uses internal port 5432 |

Process environment values override .env. Run from the repository root.

```sh
cd backend
python -m venv .venv
```

Activate with `.venv\Scripts\Activate.ps1` in PowerShell or `source .venv/bin/activate` in Bash. Then run the following commands in backend.

```sh
python -m pip install -r dev.txt ../agent
alembic upgrade head
alembic check
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Stop with Ctrl+C. In a development environment only, use `alembic revision --autogenerate -m "describe change"` after editing a model. Inspect the generated migration before applying it.

## Validation

Use a dedicated local test server and a role with CREATEDB. The suite creates random test databases and drops only those databases. Never grant this permission to the production API.

```sh
ruff check .
ruff format --check .
python -m pytest -q
```

The Foundation workflow runs the full Compose stack on a disposable Linux runner and tests against its database. For dependency updates, use Python 3.12 with uv in backend. Edit the .in files and regenerate both pinned lists.

```sh
uv pip compile requirements.in -o requirements.txt --no-header --no-annotate
uv pip compile dev.in -c requirements.txt -o dev.txt --no-header --no-annotate
```

## Deployment boundary

The Compose stack is for local evaluation. For a private staging host, keep the loopback binding and access it through an authenticated tunnel. Verify migrations, readiness and logs on each release. If migration fails, keep traffic off the new version and investigate before retrying. Restore the previous compatible image and database backup if needed. Public launch still requires TLS, backups, shared rate limits and the remaining operational milestones.

## Phase 3 installation

Keep the existing .env and authentication settings. Run `alembic upgrade head` and `alembic check` from backend before starting the API. With Compose, rebuild the stack. The local agent runs separately on the computer being monitored. Its secrets stay off the API server.

Install Python 3.12 and run `python -m pip install ./agent` from the repository root in an activated environment. To run the complete pytest suite also install the agent in the backend test environment. Alternatively, download the lanbridge-agent artifact from a successful Foundation run, extract it, verify its SHA256SUMS from that directory and install the .whl with pip. The [Windows walkthrough](ManualTesting.md#phase-3) uses the source install.

Use a private directory for agent.toml and agent.sqlite3. Restrict them to the service account. The database contains the bearer credential and cached data. Neither file is encrypted by the application. Keep one state directory per agent and configure it for a single API origin. Check write access, local clock, available disk space and reachability of /health/ready before pairing. The first run also checks whether local ICMP sockets work.

### Optional Linux service

Install the wheel in a virtual environment at /opt/lanbridge. Use a dedicated unprivileged lanbridge account. Create /var/lib/lanbridge owned by that account with mode 0700. Copy agent/example.toml there as agent.toml with mode 0600. Edit the API URL and exact allowed addresses. Use a host that permits unprivileged ICMP echo for the service group.

From the repository root, after creating the pairing code, run the following on a systemd host.

```sh
sudo -u lanbridge /opt/lanbridge/bin/lanbridge-agent pair --config /var/lib/lanbridge/agent.toml
sudo -u lanbridge /opt/lanbridge/bin/lanbridge-agent once --config /var/lib/lanbridge/agent.toml
sudo install -m 0644 agent/lanbridge-agent.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now lanbridge-agent
sudo systemctl status lanbridge-agent
```

For removal, stop and disable the service, revoke the agent in the API, remove the service unit and reload systemd. Uninstall the package with `python -m pip uninstall lanbridge-agent` in its environment. Remove the private configuration and SQLite file separately when their data is no longer needed.
