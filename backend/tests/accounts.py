from email import message_from_bytes

AUTH = "/api/v1/auth"
ORGS = "/api/v1/organizations"
PASSWORD = "test-only-long-password"


def mail(client, purpose):
    (path,) = client.app.state.auth.outbox.glob("*.eml")
    message = message_from_bytes(path.read_bytes())
    path.unlink()
    assert purpose in message["Subject"]
    return message.get_payload(decode=True).decode().splitlines()[2]


def bearer(tokens):
    return {"Authorization": "Bearer " + tokens["access_token"]}


def account(client, name="alice"):
    body = {"email": f"{name}@example.com", "password": PASSWORD}
    assert client.post(AUTH + "/register", json=body).status_code == 202
    assert (
        client.post(AUTH + "/verify", json={"code": mail(client, "verify")}).status_code
        == 201
    )
    return client.post(AUTH + "/login", json=body).json()
