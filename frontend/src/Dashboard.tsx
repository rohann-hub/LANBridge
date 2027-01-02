import { useEffect, useState } from "react"
import { useIsFetching, useQuery } from "@tanstack/react-query"
import { motion } from "motion/react"
import {
  Activity,
  Building2,
  ChevronRight,
  Cpu,
  HardDrive,
  LayoutDashboard,
  LogOut,
  MemoryStick,
  Monitor,
  Network,
  Plus,
  RefreshCw,
  Server,
  Settings2,
  UserRound,
} from "lucide-react"
import { api, ApiError, cache, logout, useResource } from "./lib/api"
import {
  currentSample,
  deviceState,
  format,
  hostMetrics,
  type Agent,
  type Device,
  type HostMetric,
  type Metric,
  type Organization,
  type Site,
  type Snapshot,
} from "./lib/metrics"
import { Brand, Loading, Notice, Select, State, Theme } from "./components/shared"
import { Action } from "./components/Action"
import { Button } from "./components/ui/button"
import { AddSite, Agents, Join, Settings } from "./Manage"
import { History } from "./History"
import { Devices, DeviceDetail } from "./Devices"

const nav = { Overview: LayoutDashboard, Devices: Monitor, Agents: Server, Organization: Settings2 }
type Page = keyof typeof nav
const resources = { cpu_pct: Cpu, memory_pct: MemoryStick, disk_pct: HardDrive }

function MonitorView({
  org,
  agent,
  page,
  showDevices,
}: {
  org: Organization
  agent: Agent
  page: Page
  showDevices: () => void
}) {
  const path = `/organizations/${org.id}/agents/${agent.agent_id}`
  const devices = useResource<Device[]>(path + "/devices", 30000)
  const snapshot = useQuery({
    queryKey: [path, "latest"],
    refetchInterval: 15000,
    queryFn: async () => {
      try {
        return await api<Snapshot>(path + "/latest")
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) return null
        throw e
      }
    },
  })
  const [id, setId] = useState("")
  const [metric, setMetric] = useState<Metric>("cpu_pct")
  const error = devices.error ?? snapshot.error
  if (error) return <Notice error={error} retry={() => cache.invalidateQueries()} />
  if (!devices.data || snapshot.isPending) return <Loading />
  const sample = currentSample(agent, snapshot.data)
  const checks = sample?.checks ?? []
  const detail = devices.data.find((d) => d.device_id === id)
  const props = {
    path,
    writable: org.role === "owner" && !["expired", "revoked"].includes(agent.state),
    checks,
  }
  if (detail) return <DeviceDetail {...props} device={detail} back={() => setId("")} />
  const reachable = checks.filter((c) => deviceState(c) === "Reachable").length
  return (
    <>
      {!sample && (
        <p role="status" className="banner">
          {["expired", "revoked"].includes(agent.state)
            ? "Pair a new agent to resume monitoring."
            : snapshot.data
              ? `Last reading: ${new Date(snapshot.data.sample.observed_at).toLocaleString()}. Waiting for a current sample.`
              : "Waiting for the first upload. Run the paired agent to start monitoring."}
        </p>
      )}
      {page === "Overview" && (
        <>
          <div className="cards">
            {(Object.keys(resources) as HostMetric[]).map((m) => {
              const Icon = resources[m]
              const value = sample?.host[m]
              return (
                <button
                  key={m}
                  className={"panel kpi " + m}
                  onClick={() => setMetric(m)}
                  aria-pressed={metric === m}
                >
                  <span>
                    <Icon size={17} />
                    {hostMetrics[m]} usage
                  </span>
                  <strong>{format(value, m)}</strong>
                  <span className="meter">
                    <i style={{ width: (value ?? 0) + "%" }} />
                  </span>
                </button>
              )
            })}
            <button className="panel kpi" onClick={showDevices}>
              <span>
                <Network size={17} />
                Reachable devices
              </span>
              <strong>
                {sample ? reachable : "—"}
                <small> / {devices.data.length}</small>
              </strong>
              <span className="meter">
                <i
                  style={{
                    width: (devices.data.length ? (100 * reachable) / devices.data.length : 0) + "%",
                  }}
                />
              </span>
            </button>
          </div>
          <History path={path} metric={metric} choose={setMetric} />
        </>
      )}
      <Devices
        {...props}
        devices={devices.data}
        open={(d) => {
          setId(d)
          window.scrollTo(0, 0)
        }}
      />
    </>
  )
}

function Workspace({
  org,
  select,
  page,
  navigate,
}: {
  org: Organization
  select: (id: string) => void
  page: Page
  navigate: (page: Page) => void
}) {
  const prefix = "/organizations/" + org.id
  const sites = useResource<Site[]>(prefix + "/sites", 30000)
  const agents = useResource<Agent[]>(prefix + "/agents", 15000)
  const [chosen, setChosen] = useState("")
  const [site, setSite] = useState("")
  useEffect(() => {
    if (!chosen && agents.data) {
      const available = agents.data.filter((a) => !site || a.site_id === site)
      setChosen((available.find((a) => a.state === "online") ?? available[0])?.agent_id ?? "")
    }
  }, [agents.data, site, chosen])
  const error = sites.error ?? agents.error
  if (error) return <Notice error={error} retry={() => cache.invalidateQueries()} />
  if (!sites.data || !agents.data) return <Loading />
  const list = agents.data.filter((a) => !site || a.site_id === site)
  const agent =
    list.find((a) => a.agent_id === chosen) ?? list.find((a) => a.state === "online") ?? list[0]
  const owner = org.role === "owner"
  const props = { org, sites: sites.data }
  function choose(id: string) {
    setSite("")
    setChosen(id)
    navigate("Overview")
  }
  return (
    <motion.div
      className="stack"
      key={page}
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.16 }}
    >
      <div className="row page-head">
        <div>
          <h1>{page === "Overview" ? "Network overview" : page}</h1>
          {agent && page !== "Organization" && page !== "Agents" && (
            <div className="actions agent-line">
              <State value={agent.state} />
              <span>
                {agent.last_seen
                  ? "Last heartbeat " + new Date(agent.last_seen).toLocaleString()
                  : "No heartbeat yet"}
              </span>
            </div>
          )}
        </div>
        {(page === "Overview" || page === "Devices") && sites.data.length > 0 && (
          <div className="actions filters">
            <Select
              label="Filter site"
              value={site}
              onChange={(e) => {
                setSite(e.target.value)
                setChosen("")
              }}
            >
              <option value="">All sites</option>
              {sites.data.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </Select>
            {agent && (
              <Select
                label="Active agent"
                value={agent.agent_id}
                onChange={(e) => setChosen(e.target.value)}
              >
                {list.map((a) => (
                  <option key={a.agent_id} value={a.agent_id}>
                    {a.name} · {a.agent_id.slice(0, 6)}
                  </option>
                ))}
              </Select>
            )}
          </div>
        )}
      </div>
      {page === "Organization" ? (
        <Settings {...props} select={select} />
      ) : page === "Agents" ? (
        <Agents {...props} choose={choose} agents={agents.data} />
      ) : agent ? (
        <MonitorView
          key={agent.agent_id}
          org={org}
          agent={agent}
          page={page}
          showDevices={() => navigate("Devices")}
        />
      ) : (
        <section className="panel onboarding">
          <Server />
          <h2>{sites.data.length ? "Connect a monitoring agent" : "Add your first site"}</h2>
          <p>
            {owner
              ? "Group devices by site and pair an agent to start collecting measurements."
              : "Ask the owner to connect an agent to this site."}
          </p>
          {owner &&
            (sites.data.length ? (
              <Button onClick={() => navigate("Agents")}>Connect agent</Button>
            ) : (
              <AddSite org={org} />
            ))}
        </section>
      )}
    </motion.div>
  )
}

export default function Dashboard() {
  const me = useResource<{ email: string }>("/auth/me", 60000)
  const orgs = useResource<Organization[]>("/organizations", 30000)
  const [page, setPage] = useState<Page>("Overview")
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [page])
  const [id, setId] = useState("")
  const [offline, setOffline] = useState(!navigator.onLine)
  const fetching = useIsFetching()
  useEffect(() => {
    const changed = () => setOffline(!navigator.onLine)
    window.addEventListener("online", changed)
    window.addEventListener("offline", changed)
    return () => {
      window.removeEventListener("online", changed)
      window.removeEventListener("offline", changed)
    }
  }, [])
  function select(id: string) {
    setId(id)
    setPage("Overview")
  }
  const org = orgs.data?.find((o) => o.id === id) ?? orgs.data?.[0]
  const error = me.error ?? orgs.error
  return (
    <div className="shell">
      <a href="#main" className="skip">
        Skip to content
      </a>
      <aside className="sidebar">
        <Brand />
        {org && (
          <div className="org">
            <Building2 size={17} />
            <Select label="Workspace" value={org.id} onChange={(e) => select(e.target.value)}>
              {orgs.data!.map((o) => (
                <option value={o.id} key={o.id}>
                  {o.name}
                </option>
              ))}
            </Select>
          </div>
        )}
        {org && (
          <nav aria-label="Workspace navigation">
            {(Object.keys(nav) as Page[]).map((p) => {
              const Icon = nav[p]
              return (
                <button
                  key={p}
                  onClick={() => setPage(p)}
                  aria-current={page === p ? "page" : undefined}
                >
                  <Icon size={18} />
                  {p}
                </button>
              )
            })}
          </nav>
        )}
        <div className="account-block">
          <div className="item">
            <UserRound size={17} />
            <span>{me.data?.email}</span>
          </div>
          <button onClick={() => void logout()}>
            <LogOut size={17} />
            Sign out
          </button>
          <Action
            title="Sign out everywhere"
            danger
            description={`End every LANBridge session for ${me.data?.email ?? "this account"}, including this browser.`}
            task={() => logout(true)}
            trigger={
              <button
                className="all-sessions"
                aria-label="Sign out everywhere"
                title="Sign out everywhere"
              >
                <UserRound size={17} />
                <span>Sign out everywhere</span>
              </button>
            }
          />
        </div>
      </aside>
      <div className="work">
        <header>
          <div className="actions crumb">
            <Activity size={17} />
            <span>{org?.name ?? "LANBridge"}</span>
            <ChevronRight size={14} />
            {org ? page : "Welcome"}
          </div>
          <div className="actions">
            <Button
              variant="outline"
              disabled={offline || !!fetching}
              size="icon"
              aria-label="Refresh readings"
              onClick={() => cache.invalidateQueries()}
            >
              <RefreshCw className={fetching ? "animate-spin" : ""} />
            </Button>
            <Theme />
          </div>
        </header>
        <main id="main" tabIndex={-1}>
          {offline && (
            <div className="notice" role="alert">
              Offline. Monitoring will resume when you reconnect.
            </div>
          )}
          <div hidden={offline}>
            {error ? (
              <Notice error={error} retry={() => cache.invalidateQueries()} />
            ) : orgs.isPending || me.isPending ? (
              <Loading />
            ) : org ? (
              <Workspace key={org.id} org={org} select={select} page={page} navigate={setPage} />
            ) : (
              <section className="panel onboarding">
                <Plus />
                <h1>Set up your workspace</h1>
                <p>Create an organization or join a team using your invitation code.</p>
                <Join select={select} />
              </section>
            )}
          </div>
        </main>
      </div>
    </div>
  )
}
