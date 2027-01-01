import hashlib
import secrets
import smtplib
import ssl
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException
from pydantic import EmailStr, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import delete, func
from sqlalchemy.orm import Session

from app.models import Ticket


class AuthSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_prefix="LANBRIDGE_",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,
    )
    jwt_secret: SecretStr = Field(min_length=32)
    outbox: Path | None = None
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_user: str | None = None
    smtp_password: SecretStr | None = None
    sender: EmailStr | None = None

    def send(self, recipient: str, purpose: str, code: str, minutes: int) -> None:
        message = EmailMessage()
        message["Subject"] = f"LANBridge {purpose} code"
        message["To"] = recipient
        message["From"] = self.sender or "local@localhost"
        message.set_content(
            f"Your {purpose} code expires in {minutes} minutes.\n\n{code}\n\nIgnore this message if you did not request it."
        )
        try:
            if self.outbox:
                self.outbox.mkdir(mode=0o700, parents=True, exist_ok=True)
                path = self.outbox / f"{uuid4()}.eml"
                path.touch(mode=0o600, exist_ok=False)
                path.write_bytes(message.as_bytes())
                return
            if self.smtp_host and self.sender:
                with smtplib.SMTP(self.smtp_host, self.smtp_port, timeout=10) as smtp:
                    smtp.starttls(context=ssl.create_default_context())
                    if self.smtp_user and self.smtp_password:
                        smtp.login(
                            self.smtp_user, self.smtp_password.get_secret_value()
                        )
                    smtp.send_message(message)
                return
        except OSError:
            pass
        raise HTTPException(503, "Email delivery unavailable")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def issue(
    db: Session,
    config: AuthSettings,
    email: str,
    purpose: str,
    *,
    organization_id: UUID | None = None,
    role: str | None = None,
    password_hash: str | None = None,
) -> None:
    minutes = 15 if purpose == "reset" else 1440
    token = secrets.token_urlsafe(32)
    db.execute(
        delete(Ticket).where(
            Ticket.email == email,
            Ticket.purpose == purpose,
            Ticket.organization_id == organization_id,
        )
    )
    db.add(
        Ticket(
            digest=digest(token),
            email=email,
            purpose=purpose,
            expires_at=datetime.now(UTC) + timedelta(minutes=minutes),
            organization_id=organization_id,
            role=role,
            password_hash=password_hash,
        )
    )
    db.flush()
    config.send(email, purpose, token, minutes)


def consume(db: Session, code: SecretStr, purpose: str) -> Ticket:
    ticket = db.scalar(
        delete(Ticket)
        .where(
            Ticket.digest == digest(code.get_secret_value()),
            Ticket.purpose == purpose,
            Ticket.expires_at > func.now(),
        )
        .returning(Ticket)
    )
    if ticket is None:
        raise HTTPException(400, "Invalid or expired code")
    return ticket
