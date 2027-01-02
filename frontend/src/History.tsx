import { lazy, Suspense, useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { ChartNoAxesCombined, Table2 } from "lucide-react"
import { api } from "./lib/api"
import {
  hostMetrics,
  deviceMetrics,
  format,
  historyPath,
  ranges,
  type Point,
  type Metric,
  type RangeKey,
} from "./lib/metrics"
import { Loading, Notice, Select } from "./components/shared"
import { Button } from "./components/ui/button"

const Plot = lazy(() => import("./components/Plot"))
const colors: Record<string, string> = { cpu_pct: "#8364ff", memory_pct: "#159e89", disk_pct: "#e29238" }
const periods = {
  raw: "Raw readings",
  hour: "Hourly average",
  day: "Daily average",
  week: "Weekly average",
}
export function History({
  path,
  metric,
  choose,
  device,
}: {
  path: string
  metric: Metric
  choose: (m: Metric) => void
  device?: string
}) {
  const [range, setRange] = useState<RangeKey>("1h")
  const [table, setTable] = useState(false)
  const metrics = device ? deviceMetrics : hostMetrics
  const color = colors[metric] ?? "#5281ef"
  const query = useQuery({
    queryKey: [path, "history", metric, range, device],
    queryFn: async () => {
      const end = Date.now()
      const rows = await api<Point[]>(historyPath(path, metric, range, end, device))
      return { end, rows }
    },
    refetchInterval: range === "1h" ? 15000 : 60000,
  })
  const rows = query.data?.rows ?? []
  const valid = rows.filter((p) => p.value !== null)
  const samples = valid.reduce((n, p) => n + p.samples, 0)
  const mean = samples ? valid.reduce((n, p) => n + p.value! * p.samples, 0) / samples : null
  const peak = valid.length ? Math.max(...valid.map((p) => p.value!)) : null
  return (
    <section className="panel history" aria-label="Performance history">
      <div className="row chart-head">
        <div className="actions">
          <h2>{device ? "Network history" : "Resource history"}</h2>
          <Select label="Metric" value={metric} onChange={(e) => choose(e.target.value as Metric)}>
            {Object.entries(metrics).map(([key, label]) => (
              <option key={key} value={key}>
                {label}
              </option>
            ))}
          </Select>
        </div>
        <div className="actions">
          <div role="group" aria-label="Time range" className="segments">
            {(Object.keys(ranges) as RangeKey[]).map((r) => (
              <button key={r} aria-pressed={r === range} onClick={() => setRange(r)}>
                {r}
              </button>
            ))}
          </div>
          <Button
            size="icon"
            variant="outline"
            aria-label={table ? "Show chart" : "Show data table"}
            onClick={() => setTable(!table)}
          >
            {table ? <ChartNoAxesCombined /> : <Table2 />}
          </Button>
        </div>
      </div>
      {query.isPending ? (
        <Loading label="Loading history…" />
      ) : query.error ? (
        <Notice error={query.error} retry={query.refetch} />
      ) : (
        <>
          <div className="stats">
            <span>
              <i style={{ background: color }} />
              {periods[ranges[range].period]}
            </span>
            <span>
              Mean <strong>{format(mean, metric)}</strong>
            </span>
            <span>
              {ranges[range].period === "raw" ? "Peak" : "Peak average"}{" "}
              <strong>{format(peak, metric)}</strong>
            </span>
            <span>
              {samples.toLocaleString()} {samples === 1 ? "sample" : "samples"}
            </span>
          </div>
          {table && rows.length ? (
            <div className="history-table" role="region" tabIndex={0} aria-label="History data">
              <table>
                <thead>
                  <tr>
                    <th>Local time</th>
                    <th>Value</th>
                    <th>Samples</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((p, i) => (
                    <tr key={i}>
                      <td>{new Date(p.time).toLocaleString()}</td>
                      <td>{format(p.value, metric)}</td>
                      <td>{p.samples}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : valid.length ? (
            <Suspense fallback={<Loading />}>
              <Plot points={rows} end={query.data.end} range={range} metric={metric} color={color} />
            </Suspense>
          ) : (
            <div className="empty">
              <ChartNoAxesCombined size={28} />
              <p>No readings for this range.</p>
              <small>
                {metric.endsWith("_bps")
                  ? "Interface rates need two valid SNMP samples."
                  : "Try a longer range or check the agent."}
              </small>
            </div>
          )}
        </>
      )}
    </section>
  )
}
