# HTTP API

The local base URL is `http://127.0.0.1:8000`. Both checks accept GET without parameters, a request body or credentials. Responses are JSON. No user, device or monitoring endpoints exist in Phase 1.

| Request | Status | Response | Meaning |
| --- | --- | --- | --- |
| GET /health/live | 200 | `{"status":"alive"}` | The web process responds |
| GET /health/ready | 200 | `{"status":"ready"}` | The database can read the mapped organization columns |
| GET /health/ready | 503 | `{"detail":"Database unavailable"}` | Connection, permission or schema check failed |

```sh
curl -i http://127.0.0.1:8000/health/live
curl -i http://127.0.0.1:8000/health/ready
```

The API logs the database exception class on failure. Responses omit database addresses, credentials and SQL. Readiness does not verify write access or future schema changes. Run Alembic checks separately.

Interactive documentation is at `/docs`, the schema at `/openapi.json` and the reference at `/redoc`.

## Planned authentication

Phase 2 will add user authentication, expiring access tokens, refresh and organization role checks. Phase 3 will give agents separate revocable credentials limited to an assigned site. Future business routes will use /api/v1. Do not send login credentials to the current health endpoints.
