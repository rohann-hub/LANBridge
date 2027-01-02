# API reference

Run the [manual checks](ManualTesting.md) in Swagger at http://127.0.0.1:8000/docs. See /openapi.json for request schemas. Send JSON using Content-Type application/json. Use the full prefix shown for each group.

## Health checks

No credentials required. GET /health/live returns 200 and `{"status":"alive"}`. GET /health/ready checks all mapped tables and returns 200 with `{"status":"ready"}` or 503 with `{"detail":"Database unavailable"}`. These routes do not check email delivery.

## Accounts · /api/v1/auth

Use an email address and a password of 12–128 characters. The server normalizes emails to lowercase. Replace example credentials and codes before testing. Unknown fields are rejected.

| Method and suffix | Request body | Success |
| --- | --- | --- |
| POST /register | `{"email":"alice@example.com","password":"replace-this-password"}` | 202 accepted. Check the mailbox for a verification code |
| POST /verify | `{"code":"verification-code"}` | 201 with id and email |
| POST /login | Same fields as register | 200 token pair |
| POST /refresh | `{"refresh_token":"current-refresh-token"}` | 200 new token pair. Discard the old refresh token |
| POST /forgot-password | `{"email":"alice@example.com"}` | 202 accepted |
| POST /reset-password | `{"code":"reset-code","password":"replacement-password"}` | 204. All sessions revoked |
| GET /me | Bearer required, no body | 200 with id, email and session_id |
| POST /logout | Bearer required, no body | 204. Current session revoked |
| POST /logout-all | Bearer required, no body | 204. All sessions revoked |

A successful login or refresh returns this shape.

```json
{"access_token":"<signed JWT>","refresh_token":"<opaque value>","token_type":"bearer","expires_in":900}
```

Send `Authorization: Bearer <access_token>` on protected requests. In Swagger paste only the access token in Authorize. An access token expires after 15 minutes or when its session ends. Refresh rotates the secret, without extending the seven-day session. Previous access tokens in that session remain valid until expiry or revocation.

Registration and reset requests return `{"status":"accepted"}` regardless of account existence. This means the request was accepted for processing, not that email arrived. Verification and invite codes last 24 hours. Reset codes last 15 minutes. Each is single-use and limited to its purpose. Account POST routes allow 10 requests per IP per route per minute in each process.

## Organizations · /api/v1/organizations

All routes require a bearer token. Use UUIDs for {org} and {user}. Names must have 1–120 characters after trimming. Owner permissions apply only inside the selected organization.

| Method and suffix | Who | Input and response |
| --- | --- | --- |
| POST (no suffix) | Signed in | `{"name":"Office"}` → 201 with id, name and owner role |
| GET (no suffix) | Signed in | 200 array of id, name and role for each membership |
| GET /{org} | Member | 200 with id, name and current role |
| PATCH /{org} | Owner | `{"name":"Main office"}` → 200 with id and name |
| POST /{org}/invitations | Owner | `{"email":"bob@example.com","role":"viewer"}` → 202 accepted |
| POST /{org}/invitations/revoke | Owner | `{"email":"bob@example.com"}` → 204 |
| POST /accept | Invited account | `{"code":"invite-code"}` → 201 with organization_id and role |
| GET /{org}/members | Owner | 200 array of id, email and role |
| PATCH /{org}/members/{user} | Owner | `{"role":"operator"}` → 204. Valid roles here are operator and viewer |
| DELETE /{org}/members/{user} | Owner | 204. The account remains active outside this organization |
| POST /{org}/transfer/{user} | Owner | No body. 204. The previous owner becomes an operator |
| POST /{org}/sites | Owner | `{"name":"HQ","timezone":"Asia/Kolkata"}` → 201 with id, name and timezone. Defaults to UTC |
| GET /{org}/sites | Member | 200 array of sites in this organization |

## Errors

Errors contain a detail field. Validation errors list field locations and error types without submitted values. A 204 has no response body.

| HTTP | Meaning |
| --- | --- |
| 400 | Invalid, expired or already used code |
| 401 | Invalid credentials, expired session or missing bearer |
| 403 | Wrong role or invitation email |
| 404 | Organization is absent or outside your memberships, or the target member is missing |
| 409 | Duplicate record or attempt to remove or demote the owner |
| 422 | Invalid body, field, time zone or UUID |
| 429 | Authentication request limit reached. Wait 60 seconds |
| 503 | Database unavailable or invitation delivery failed |

## Phase 3 · Monitoring

Human endpoints use the Phase 2 JWT. In the paths below, **O** means `/api/v1/organizations/{organization_id}` and **A** means `O/agents/{agent_id}`. Replace each placeholder with its UUID.

| Method and path | Permission | Request and result |
| --- | --- | --- |
| POST O/sites/{site_id}/pairings | Owner | `{"name":"Office PC"}` → 201 with agent_id, code and expires_at. A code lasts ten minutes and can be redeemed once |
| GET O/agents | Member | 200 array of agent_id, site_id, name, state, last_seen, heartbeat and revision |
| POST A/revoke | Owner | No body. 204 disables both pairing and existing credentials |
| GET A/devices | Member | 200 array of active device records |
| POST A/devices | Owner | `{"name":"Lab","address":"127.0.0.1","interface":null}` → 201 with device_id and submitted fields |
| PUT A/devices/{device_id} | Owner | Same full input as create. 200 returns the replacement. Omit interface to turn off SNMP |
| DELETE A/devices/{device_id} | Owner | 204 archives the device |
| GET A/latest | Member | 200 with received_at and sample, or 404 before a first upload |

An active device needs a unique name and address on its agent. Use an exact RFC 1918 IPv4 address or 127.0.0.1. The interface is the positive SNMP ifIndex. The 65th active device, duplicate names or duplicate addresses return 409. Other organizations receive 404. Non-owner members cannot write.

### Agent protocol

The CLI handles these calls. Do not use a user JWT here. POST /api/v1/agent/enroll takes `{"code":"one-time-code"}` without authorization and returns 201 with agent_id and token. Invalid or consumed codes return 400. Send this token as a bearer credential only to the paired API. Missing or revoked credentials return 401.

- GET /api/v1/agent/config returns revision and devices.
- POST /api/v1/agent/heartbeat accepts version, revision, queued, dropped, last_poll, last_upload and optional clock_offset_s. Times are ISO 8601 or null before the first cycle. It returns server_time and revision. Agent states are pending, expired, paired, online, silent and revoked.
- POST /api/v1/agent/batches accepts one observation and up to 64 distinct device checks. The example below uses illustrative IDs and time. Use the current time and assigned IDs.

```json
{
  "batch_id": "1c1670de-677f-4cf6-a67b-a69d16ed937f",
  "observed_at": "2027-01-02T08:00:00Z",
  "revision": 2,
  "host": {"cpu_pct": 12, "memory_pct": 45, "disk_pct": 35},
  "checks": [{
    "device_id": "123e4567-e89b-12d3-a456-426614174000",
    "address": "127.0.0.1",
    "sent": 3, "replies": 2, "latency_ms": 12, "loss_pct": 33.33
  }]
}
```

A new batch returns 201 with `{"stored":true}`. An identical retry returns 200. Conflicting reuse returns 409. Invalid measurements, duplicate devices, unassigned devices, future revisions or times outside the previous 25 hours and next five minutes return 422. An older revision may be replayed after a device edit. The timestamp remains the original observation time.

A successful probe sends three messages. No replies means loss_pct is 100 and latency_ms is null. A blocked or unavailable check has sent and replies equal to zero, null measurements and an error of not_allowed or icmp_unavailable. SNMP fields include interface, snmp (baseline, ok or unavailable), in_bps and out_bps. Rates appear only on valid intervals.

## Phase 4 history

**GET** `/api/v1/organizations/{organization_id}/agents/{agent_id}/history` uses the signed-in member's bearer access token. Owners, operators and viewers can read. The agent token only uploads data and manages its heartbeat and configuration.

| Query parameter | Meaning |
| --- | --- |
| metric | Host metric `cpu_pct` (default), `memory_pct` or `disk_pct`. Device metric `latency_ms`, `loss_pct`, `in_bps`, `out_bps`, `sent` or `replies` |
| device_id | UUID required for device metrics. Omit for the host. Archived devices remain queryable by their original ID |
| period | `raw` (default), `hour`, `day` or `week` |
| start, end | ISO 8601 timestamps with UTC Z or an offset. End defaults to now and start defaults to one hour before end. Encode a plus sign as %2B in URLs |

Example query appended to the history path

```text
?metric=cpu_pct&period=hour&start=2027-01-02T04:00:00Z&end=2027-01-02T06:00:00Z
```

Example 200 response

```json
[
  {"time":"2027-01-02T04:00:00Z","value":27.5,"samples":120},
  {"time":"2027-01-02T05:00:00Z","value":32.0,"samples":17}
]
```

Raw results include start and exclude end. Use up to 24 hours per raw request. A summary request can cover up to 731 days and returns whole UTC buckets intersecting the interval. Weeks begin on Monday. Use aligned boundaries for exact comparisons. Each point includes the observation or bucket start time, the reading or arithmetic mean in the original unit and the count of valid values. Summaries can change as new samples arrive. There is no interpolation. Missing measurements give null and zero samples. Empty periods are absent. An empty series returns 200 and `[]`.

Results are ascending, limited to 5,000 points and marked no-store. Split large windows at aligned boundaries. Missing or invalid login returns 401. Unrelated organizations, agents or devices return 404. Invalid metrics, device combinations, ranges, missing offsets or excessive point counts return 422. Database failures return 503. No worker or broker credential is accepted by this route.

The upload and latest routes remain unchanged. Duplicate IDs are compared while the raw record exists. After expiry an original replay is outside the 25-hour upload window. Always issue a new batch ID for a new observation.

## Dashboard requests

The browser uses same-origin `/api/v1` and existing human endpoints. It polls agents and latest readings every 15 seconds in the monitoring view, organizations, sites and inventory every 30 seconds and the account every minute. A first-upload 404 from latest shows a waiting message. Other request failures show an error. Refresh and reconnect trigger active reads. Sign-in, refresh and membership changes use the contracts above.

| Range | History period | Requested window | Refresh |
| --- | --- | --- | --- |
| 1h | raw | 1 hour | 15 seconds |
| 24h | raw | 24 hours | 60 seconds |
| 7d | hour | 7 days | 60 seconds |
| 30d | day | 30 days | 60 seconds |
| 1y | week | 365 days | 60 seconds |

Each request sends explicit UTC start and end times. Tables display browser-local times. The first point of an aggregate may precede the window because the API returns whole UTC buckets. Peak average is the highest bucket mean. Device metrics send the selected device ID. Host requests omit it. The browser never enrolls an agent or uploads measurements.
