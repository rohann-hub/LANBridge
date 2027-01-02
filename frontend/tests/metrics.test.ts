import { test } from "node:test"
import assert from "node:assert/strict"
import {
  chartData,
  format,
  currentSample,
  deviceState,
  historyPath,
  type Agent,
  type Check,
  type Snapshot,
} from "../src/lib/metrics.ts"

const point = (seconds: number, value: number | null = 0) => ({
  time: new Date(seconds * 1000).toISOString(),
  value,
  samples: value === null ? 0 : 1,
})
test("raw history breaks the line across missed uploads and explicit null readings", () => {
  const input = [point(0), point(30, null), point(60, 14), point(120, 12)]
  assert.deepEqual(chartData(input, "1h", "cpu_pct"), [
    [0, 0],
    [30000, null],
    [60000, 14],
    [90000, null],
    [120000, 12],
  ])
})
test("interface cadence and missing hourly buckets", () => {
  assert.equal(chartData([point(0), point(60)], "24h", "in_bps").length, 2)
  assert.deepEqual(chartData([point(0), point(7200)], "7d", "memory_pct")[1], [3600000, null])
})
test("format preserves valid zeroes, nulls and scales bandwidth", () => {
  assert.equal(format(null, "loss_pct"), "—")
  assert.equal(format(0, "loss_pct"), "0%")
  assert.equal(format(1234567, "out_bps"), "1.23 Mbps")
  assert.equal(format(1.234, "latency_ms"), "1.23 ms")
})
test("history URLs scope devices and bound raw and weekly ranges", () => {
  const params = (str: string) => new URL(str, "http://localhost").searchParams
  const raw = params(historyPath("/a", "cpu_pct", "24h", 86400000))
  assert.equal(raw.get("start"), new Date(0).toISOString())
  assert.equal(raw.has("device_id"), false)
  const weekly = params(historyPath("/a", "loss_pct", "1y", 0, "d"))
  assert.equal(weekly.get("device_id"), "d")
  assert.equal(weekly.get("period"), "week")
  assert.equal(weekly.get("metric"), "loss_pct")
})
test("no stale sample, wrong revision or silent agent shown as live", () => {
  const agent: Agent = {
    agent_id: "a",
    site_id: "s",
    name: "Lab",
    state: "online",
    revision: 2,
    heartbeat: null,
    last_seen: null,
  }
  const snapshot: Snapshot = {
    sample: {
      host: { cpu_pct: 0, disk_pct: 10, memory_pct: 40 },
      observed_at: new Date(0).toISOString(),
      checks: [],
      revision: 2,
    },
  }
  assert.equal(currentSample(agent, snapshot, 89999), snapshot.sample)
  assert.equal(currentSample(agent, snapshot, 90000), undefined)
  assert.equal(currentSample({ ...agent, revision: 3 }, snapshot, 100), undefined)
  assert.equal(currentSample({ ...agent, state: "silent" }, snapshot, 100), undefined)
})
test("differentiate loss, inaccessibility and missing checks", () => {
  const check = { sent: 3, replies: 3 } as Check
  assert.equal(deviceState(check), "Reachable")
  assert.equal(deviceState({ ...check, replies: 1 }), "Partial loss")
  assert.equal(deviceState({ ...check, replies: 0 }), "Unreachable")
  assert.equal(deviceState({ ...check, error: "not_allowed" }), "Unknown")
  assert.equal(deviceState(), "Unknown")
})
