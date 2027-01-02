-- Optional, only after 0004 on a TimescaleDB-enabled database with workers stopped.
SELECT create_hypertable('metric_rollups', 'bucket',
    chunk_time_interval => INTERVAL '7 days', create_default_indexes => FALSE,
    if_not_exists => TRUE, migrate_data => TRUE);
