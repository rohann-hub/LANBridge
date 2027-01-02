import { useState } from "react"
import { ArrowLeft, Archive, ChevronRight, Monitor, Pencil, Plus, Search } from "lucide-react"
import { api } from "./lib/api"
import { deviceState, format, type Device, type Check, type Metric } from "./lib/metrics"
import { Action } from "./components/Action"
import { Field, Select, State } from "./components/shared"
import { Button } from "./components/ui/button"
import { Input } from "./components/ui/input"
import { History } from "./History"

function DeviceForm({ path, device }: { path: string; device?: Device }) {
  const title = device ? "Edit device" : "Add device"
  return (
    <Action
      title={title}
      description="Use an authorized private IPv4 address or 127.0.0.1. Add the address to the agent’s local allowlist too."
      trigger={
        <Button variant={device ? "outline" : "default"}>
          {device ? <Pencil /> : <Plus />}
          {title}
        </Button>
      }
      task={(form) =>
        api(path + "/devices" + (device ? "/" + device.device_id : ""), device ? "PUT" : "POST", {
          name: form.get("name"),
          address: String(form.get("address")).trim(),
          interface: Number(form.get("interface")) || null,
        })
      }
    >
      <Field name="name" label="Device name" defaultValue={device?.name} />
      <Field
        name="address"
        label="IP address"
        defaultValue={device?.address}
        placeholder="192.168.1.1"
        maxLength={15}
      />
      <Field
        name="interface"
        label="SNMP interface index (optional)"
        required={false}
        type="number"
        min={1}
        max={2147483647}
        defaultValue={device?.interface ?? ""}
      />
    </Action>
  )
}
type DeviceProps = { path: string; writable: boolean; checks: Check[] }
export function Devices({
  path,
  writable,
  devices,
  checks,
  open,
}: DeviceProps & { devices: Device[]; open: (d: string) => void }) {
  const [search, setSearch] = useState("")
  const [filter, setFilter] = useState("All statuses")
  const rows = devices
    .map((d) => ({ d, c: checks.find((c) => c.device_id === d.device_id) }))
    .filter(
      ({ d, c }) =>
        (filter === "All statuses" || deviceState(c) === filter) &&
        (d.name + " " + d.address).toLowerCase().includes(search.trim().toLowerCase()),
    )
  return (
    <section className="panel inventory">
      <div className="panel-head">
        <h2>
          Devices <span className="count">{devices.length}</span>
        </h2>
        <div className="actions">
          <div className="input-wrap">
            <Search />
            <Input
              type="search"
              value={search}
              placeholder="Search devices"
              aria-label="Search devices"
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
          <Select label="Device status" value={filter} onChange={(e) => setFilter(e.target.value)}>
            {["All statuses", "Reachable", "Partial loss", "Unreachable", "Unknown"].map((s) => (
              <option key={s}>{s}</option>
            ))}
          </Select>
          {writable && <DeviceForm path={path} />}
        </div>
      </div>
      {rows.length ? (
        <table>
          <thead>
            <tr>
              <th>Device</th>
              <th>Status</th>
              <th>Latency</th>
              <th>Packet loss</th>
              <th>Interface</th>
              <th aria-label="Details" />
            </tr>
          </thead>
          <tbody>
            {rows.map(({ d, c }) => (
              <tr key={d.device_id} className="device-row">
                <td>
                  <button className="device-button" onClick={() => open(d.device_id)}>
                    <Monitor size={18} />
                    <span>
                      {d.name}
                      <small>{d.address}</small>
                    </span>
                  </button>
                </td>
                <td>
                  <State value={deviceState(c)} />
                </td>
                <td data-label="Latency">{format(c?.latency_ms, "latency_ms")}</td>
                <td data-label="Packet loss">{format(c?.loss_pct, "loss_pct")}</td>
                <td data-label="Interface">{d.interface ?? "—"}</td>
                <td>
                  <ChevronRight size={16} aria-hidden />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <p className="empty">
          {devices.length ? "No devices match these filters." : "No devices assigned to this agent."}
        </p>
      )}
    </section>
  )
}
export function DeviceDetail({
  path,
  writable,
  checks,
  device,
  back,
}: DeviceProps & { device: Device; back: () => void }) {
  const [metric, setMetric] = useState<Metric>("latency_ms")
  const c = checks.find((i) => i.device_id === device.device_id)
  return (
    <>
      <div className="row wrap">
        <button className="link actions" onClick={back}>
          <ArrowLeft size={16} />
          All devices
        </button>
        {writable && (
          <div className="actions">
            <DeviceForm path={path} device={device} />
            <Action
              title="Archive device"
              danger
              description={`Stop monitoring ${device.name}? The device will leave the active inventory. Historical readings follow the retention policy.`}
              trigger={
                <Button variant="outline" className="danger">
                  <Archive />
                  Archive
                </Button>
              }
              task={async () => {
                await api(path + "/devices/" + device.device_id, "DELETE")
                back()
              }}
            />
          </div>
        )}
      </div>
      <section className="panel device-summary">
        <div className="actions">
          <Monitor />
          <h2>{device.name}</h2>
          <State value={deviceState(c)} />
        </div>
        <p>
          {device.address} · {device.interface ? "Interface " + device.interface : "ICMP only"}
        </p>
        <div className="stats">
          <span>
            Latency <strong>{format(c?.latency_ms, "latency_ms")}</strong>
          </span>
          <span>
            Loss <strong>{format(c?.loss_pct, "loss_pct")}</strong>
          </span>
          <span>
            Replies <strong>{c ? `${c.replies}/${c.sent}` : "—"}</strong>
          </span>
          {device.interface && (
            <span>
              SNMP <strong>{c?.snmp ?? "No current sample"}</strong>
            </span>
          )}
        </div>
        {c?.error && (
          <p>
            {c.error === "not_allowed"
              ? "Address missing from the local allowlist."
              : "ICMP unavailable on the agent."}
          </p>
        )}
      </section>
      <History path={path} metric={metric} choose={setMetric} device={device.device_id} />
    </>
  )
}
