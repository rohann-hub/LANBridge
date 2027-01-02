"""metrics

Revision ID: 0004
Revises: 0003
Create Date: 2027-01-02 05:35:02.202713

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "metric_rollups",
        sa.Column("agent_id", sa.Uuid(), nullable=False),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("metric", sa.String(), nullable=False),
        sa.Column("period", sa.String(), nullable=False),
        sa.Column("bucket", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total", sa.Numeric(), nullable=False),
        sa.Column("samples", sa.BigInteger(), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id"],
            ["agents.id"],
        ),
        sa.PrimaryKeyConstraint("agent_id", "source", "metric", "period", "bucket"),
    )
    op.create_index(
        "rollup_expiry", "metric_rollups", ["period", "bucket"], unique=False
    )
    op.add_column(
        "agent_batches",
        sa.Column(
            "processed", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.create_index("batch_expiry", "agent_batches", ["observed_at"], unique=False)
    op.create_index(
        "batch_pending",
        "agent_batches",
        ["received_at"],
        unique=False,
        postgresql_where=sa.text("NOT processed"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "batch_pending",
        table_name="agent_batches",
        postgresql_where=sa.text("NOT processed"),
    )
    op.drop_index("batch_expiry", table_name="agent_batches")
    op.drop_column("agent_batches", "processed")
    op.drop_index("rollup_expiry", table_name="metric_rollups")
    op.drop_table("metric_rollups")
