# Install and run LANBridge

Use the repository root unless a step says otherwise. Choose Compose for a local deployment or native Python for development. Phase 1 has no login or network agent. Keep the service private.

## Option A — Docker Compose

Install Docker with Compose v2. Copy the template once. On Windows PowerShell use `Copy-Item .env.example .env`. On Linux or macOS use `cp .env.example .env`. Set POSTGRES_PASSWORD in .env to a fresh random value before startup. For example, generate one with `python -c "import secrets; print(secrets.token_hex(24))"`. Never commit .env.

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
python -m pip install -r dev.txt
alembic upgrade head
alembic check
uvicorn app.main:create_app --factory --host 127.0.0.1 --port 8000
```

Stop with Ctrl+C. In a development environment only, use `alembic revision --autogenerate -m "describe change"` after editing a model. Inspect the generated migration before applying it.

## Validation

Use a dedicated test server and a role with CREATEDB. The suite creates random test databases and drops only those databases. Never grant this permission to the production API.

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

The Compose stack is for local evaluation. For a private staging host, keep the loopback binding and access it through an authenticated tunnel. Verify migrations, readiness and logs on each release. If migration fails, keep traffic off the new version and investigate before retrying. Restore the previous compatible image and database backup if needed. Public launch requires the later authentication, TLS, backup and operational milestones.
