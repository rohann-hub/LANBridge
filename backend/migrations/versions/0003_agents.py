"""agents

Revision ID: 0003
Revises: 0002
Create Date: 2027-01-02 02:55:16.337984

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "agents",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("pairing_hash", sa.String(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=True),
        sa.Column("revoked", sa.Boolean(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("last_seen", sa.DateTime(timezone=True), nullable=True),
        sa.Column("heartbeat", postgresql.JSONB(), nullable=True),
        sa.ForeignKeyConstraint(
            ["site_id"],
            ["sites.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pairing_hash"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_agents_site_id"), "agents", ["site_id"], unique=False)
    op.create_table(
        "agent_batches",
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("batch_id", sa.Uuid(), nullable=False),
        sa.Column("observed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("payload", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
        ),
        sa.PrimaryKeyConstraint("agent_id", "batch_id"),
    )
    op.create_index(
        "agent_observation", "agent_batches", ["agent_id", "observed_at"], unique=False
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("address", sa.String(), nullable=False),
        sa.Column("interface", sa.Integer(), nullable=True),
        sa.Column("archived", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "active_agent_address",
        "devices",
        ["agent_id", "address"],
        unique=True,
        postgresql_where=sa.text("NOT archived"),
    )
    op.create_index(
        "active_agent_name",
        "devices",
        ["agent_id", "name"],
        unique=True,
        postgresql_where=sa.text("NOT archived"),
    )
    op.create_index(op.f("ix_devices_agent_id"), "devices", ["agent_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_devices_agent_id"), table_name="devices")
    op.drop_index(
        "active_agent_name",
        table_name="devices",
        postgresql_where=sa.text("NOT archived"),
    )
    op.drop_index(
        "active_agent_address",
        table_name="devices",
        postgresql_where=sa.text("NOT archived"),
    )
    op.drop_table("devices")
    op.drop_index("agent_observation", table_name="agent_batches")
    op.drop_table("agent_batches")
    op.drop_index(op.f("ix_agents_site_id"), table_name="agents")
    op.drop_table("agents")
