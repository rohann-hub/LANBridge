"""Time series use observation time, even when an agent replays an old reading."""

from datetime import UTC, datetime, timedelta
from typing import Literal, get_args
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from pydantic import AwareDatetime, BaseModel
from sqlalchemy import text

from app.agents import NODE, scoped
from app.auth import DB
from app.models import Device
from app.organizations import Member

router = APIRouter(tags=["Monitoring"])
HostMetric = Literal["cpu_pct", "memory_pct", "disk_pct"]
DeviceMetric = Literal["latency_ms", "loss_pct", "in_bps", "out_bps", "sent", "replies"]
Period = Literal["raw", "hour", "day", "week"]


class Point(BaseModel):
    time: datetime
    value: float | None
    samples: int


# A claimed batch and its contributions commit or roll back together. Sort keys
# before locking overlapping rollups in concurrent workers.
PROCESS = text("""
WITH pending AS (
    SELECT agent_id, batch_id FROM agent_batches
    WHERE NOT processed ORDER BY received_at LIMIT 100 FOR UPDATE SKIP LOCKED
), claimed AS (
    UPDATE agent_batches b SET processed = true
    FROM pending p WHERE b.agent_id = p.agent_id AND b.batch_id = p.batch_id
    RETURNING b.agent_id, b.observed_at, b.payload
), readings AS (
    SELECT agent_id, observed_at, source, key AS metric, value::numeric AS reading
    FROM claimed
    CROSS JOIN LATERAL (
        SELECT 'host' AS source, payload->'host' AS data
        UNION ALL
        SELECT item->>'device_id', item FROM jsonb_array_elements(payload->'checks') item
    ) sources
    CROSS JOIN LATERAL jsonb_each_text(data)
    WHERE key = ANY(:metrics)
), written AS (
    INSERT INTO metric_rollups (agent_id, source, metric, period, bucket, total, samples)
    SELECT agent_id, source, metric, period, date_trunc(period, observed_at, 'UTC'),
           coalesce(sum(reading), 0), count(reading)
    FROM readings CROSS JOIN (VALUES ('hour'), ('day')) AS periods(period)
    GROUP BY 1, 2, 3, 4, 5 ORDER BY 1, 2, 3, 4, 5
    ON CONFLICT (agent_id, source, metric, period, bucket) DO UPDATE
    SET total = metric_rollups.total + excluded.total,
        samples = metric_rollups.samples + excluded.samples
)
SELECT count(*) FROM claimed
""")


def process(connection):
    return connection.scalar(
        PROCESS, {"metrics": [*get_args(HostMetric), *get_args(DeviceMetric)]}
    )


RAW = text("""
SELECT observed_at AS time, (data ->> :metric)::numeric AS value,
       (data ->> :metric IS NOT NULL)::int AS samples
FROM agent_batches
CROSS JOIN LATERAL (
    SELECT payload->'host' AS data WHERE :source = 'host'
    UNION ALL
    SELECT item FROM jsonb_array_elements(payload->'checks') item
    WHERE item->>'device_id' = :source
) sources
WHERE agent_id = :agent AND observed_at >= :start AND observed_at < :end
ORDER BY observed_at, batch_id LIMIT 5001
""")

SUMMARY = text("""
SELECT date_trunc(:period, bucket, 'UTC') AS time,
       sum(total) / nullif(sum(samples), 0) AS value, sum(samples) AS samples
FROM metric_rollups
WHERE agent_id = :agent AND source = :source AND metric = :metric
    AND period = :stored AND bucket >= date_trunc(:period, :start, 'UTC') AND bucket < :end
GROUP BY 1 ORDER BY 1 LIMIT 5001
""")


@router.get(NODE + "/history")
def history(
    db: DB,
    membership: Member,
    agent_id: UUID,
    response: Response,
    metric: HostMetric | DeviceMetric = "cpu_pct",
    period: Period = "raw",
    device_id: UUID | None = None,
    start: AwareDatetime | None = None,
    end: AwareDatetime | None = None,
) -> list[Point]:
    """Raw observations or whole UTC buckets intersecting [start, end)."""
    scoped(db, membership.organization_id, agent_id)
    if (device_id is None) != (metric in get_args(HostMetric)):
        raise HTTPException(422, "Provide device_id only for device metrics")
    if device_id is not None:
        device = db.get(Device, device_id)
        if not device or device.agent_id != agent_id:
            raise HTTPException(404, "Device not found")

    end = end or datetime.now(UTC)
    if any(t and not 2 <= t.year <= 9998 for t in (start, end)):
        raise HTTPException(422, "Timestamp outside supported range")
    start = start or end - timedelta(hours=1)
    if not timedelta(0) < end - start <= timedelta(days=1 if period == "raw" else 731):
        raise HTTPException(
            422, "Check date order and range (1 day raw, 731 days summarized)"
        )
    if period == "week":
        # Include every daily bucket in the final week, even for a midweek end.
        last = end.astimezone(UTC) - timedelta(microseconds=1)
        end = last.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(
            days=7 - last.weekday()
        )
    rows = (
        db.execute(
            RAW if period == "raw" else SUMMARY,
            {
                "agent": agent_id,
                "source": str(device_id) if device_id else "host",
                "metric": metric,
                "start": start,
                "end": end,
                "period": period,
                "stored": "day" if period == "week" else period,
            },
        )
        .mappings()
        .all()
    )
    if len(rows) > 5000:
        raise HTTPException(422, "Narrow the range or choose a coarser period")
    response.headers["Cache-Control"] = "no-store"
    return rows
