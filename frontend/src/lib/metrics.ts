export type Organization = { id: string; name: string; role: "owner" | "operator" | "viewer" }
export type Site = { id: string; name: string; timezone: string }
export type Agent = {
  agent_id: string
  site_id: string
  name: string
  state: "paired" | "silent" | "online" | "revoked" | "expired" | "pending"
  revision: number
  last_seen: string | null
  heartbeat: null | { version: string; queued: number; dropped: number; last_upload: string | null }
}
export type Device = { device_id: string; name: string; address: string; interface: number | null }
export const hostMetrics = { cpu_pct: "CPU", memory_pct: "Memory", disk_pct: "Disk" }
export const deviceMetrics = {
  latency_ms: "Latency",
  loss_pct: "Packet loss",
  in_bps: "Inbound",
  out_bps: "Outbound",
  sent: "Packets sent",
  replies: "Replies",
}
export type HostMetric = keyof typeof hostMetrics
export type DeviceMetric = keyof typeof deviceMetrics
export type Metric = HostMetric | DeviceMetric
export type Check = Omit<Device, "name"> &
  Record<DeviceMetric, number | null> & { error: string | null; snmp: string | null }
export type Snapshot = {
  sample: { host: Record<HostMetric, number>; observed_at: string; checks: Check[]; revision: number }
}
export type Point = { time: string; value: number | null; samples: number }

export const ranges = {
  "1h": { hours: 1, period: "raw", seconds: 30 },
  "24h": { hours: 24, period: "raw", seconds: 30 },
  "7d": { hours: 168, period: "hour", seconds: 3600 },
  "30d": { hours: 720, period: "day", seconds: 86400 },
  "1y": { hours: 8760, period: "week", seconds: 604800 },
} as const
export type RangeKey = keyof typeof ranges
export function historyPath(
  path: string,
  metric: Metric,
  range: RangeKey,
  end: number,
  device?: string,
) {
  const { hours, period } = ranges[range]
  const params = new URLSearchParams({
    metric,
    period,
    start: new Date(end - hours * 3600000).toISOString(),
    end: new Date(end).toISOString(),
  })
  if (device) params.set("device_id", device)
  return path + "/history?" + params
}
export function unit(metric: Metric) {
  if (metric.endsWith("_pct")) return "%"
  if (metric.endsWith("_bps")) return " bps"
  return metric === "latency_ms" ? " ms" : ""
}
export function format(value: number | null | undefined, metric: Metric) {
  if (value == null) return "—"
  if (metric.endsWith("_bps") && value >= 1000) {
    const scale = Math.min(3, Math.floor(Math.log10(value) / 3))
    return Number((value / 1000 ** scale).toFixed(2)) + " " + ["", "k", "M", "G"][scale] + "bps"
  }
  return Number(value.toFixed(2)) + unit(metric)
}

export function chartData(points: Point[], range: RangeKey, metric: Metric) {
  const rows: [number, number | null][] = []
  const cadence =
    ranges[range].seconds * (ranges[range].period === "raw" && metric.endsWith("_bps") ? 2 : 1) * 1000
  for (const point of points) {
    const time = Date.parse(point.time)
    const last = rows.at(-1)
    if (last && time - last[0] > cadence * 1.5) rows.push([last[0] + cadence, null])
    rows.push([time, point.value])
  }
  return rows
}

export function deviceState(check?: Check) {
  if (!check || check.error || !check.sent) return "Unknown"
  if (!check.replies) return "Unreachable"
  return check.sent === check.replies ? "Reachable" : "Partial loss"
}
export function currentSample(agent: Agent, latest?: Snapshot | null, now = Date.now()) {
  if (!latest || agent.state !== "online" || latest.sample.revision !== agent.revision) return
  const age = now - Date.parse(latest.sample.observed_at)
  if (age >= -300000 && age < 90000) return latest.sample
}
