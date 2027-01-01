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
