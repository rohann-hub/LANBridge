import { useState } from "react"
import { Building2, MailPlus, MapPin, Plus, Server, UserRound, X } from "lucide-react"
import { api, useResource } from "./lib/api"
import type { Organization, Agent, Site } from "./lib/metrics"
import { Action, PairCode } from "./components/Action"
import { Field, Loading, Notice, Select, State } from "./components/shared"
import { Button } from "./components/ui/button"

type Props = { org: Organization; sites: Site[] }
export function Join({ select }: { select: (id: string) => void }) {
  return (
    <div className="actions">
      <Action
        title="Create organization"
        description="Start a workspace for your network."
        task={async (data) => {
          const org = await api<Organization>("/organizations", "POST", { name: data.get("name") })
          select(org.id)
        }}
      >
        <Field name="name" label="Organization name" />
      </Action>
      <Action
        title="Join organization"
        description="Use the invitation sent to your signed-in email."
        trigger={<Button variant="outline">Join organization</Button>}
        task={async (data) => {
          const res = await api<{ organization_id: string }>("/organizations/accept", "POST", {
            code: data.get("code"),
          })
          select(res.organization_id)
        }}
      >
        <Field name="code" label="Invitation code" />
      </Action>
    </div>
  )
}

export function AddSite({ org }: { org: Organization }) {
  return (
    <Action
      title="Add site"
      description="Group agents by their physical location."
      trigger={
        <Button>
          <Plus />
          Add site
        </Button>
      }
      task={(data) => api("/organizations/" + org.id + "/sites", "POST", Object.fromEntries(data))}
    >
      <Field name="name" label="Site name" placeholder="Head office" />
      <Field
        name="timezone"
        label="IANA time zone"
        defaultValue={Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"}
      />
    </Action>
  )
}

export function Pair({ org, sites }: { org: Organization; sites: Site[] }) {
  return (
    <Action
      title="Pair agent"
      trigger={
        <Button>
          <Plus />
          Pair agent
        </Button>
      }
      description="Create a one-time code for a computer running the LANBridge agent."
      submit="Generate code"
      task={async (data) => {
        const res = await api<{ code: string; expires_at: string }>(
          `/organizations/${org.id}/sites/${data.get("site")}/pairings`,
          "POST",
          { name: data.get("name") },
        )
        return <PairCode code={res.code} expires={res.expires_at} />
      }}
    >
      <Field name="name" label="Agent name" placeholder="Office server" />
      <label className="field">
        Site
        <Select name="site" label="Site">
          {sites.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </Select>
      </label>
    </Action>
  )
}

export function Agents({
  org,
  sites,
  agents,
  choose,
}: Props & { agents: Agent[]; choose: (id: string) => void }) {
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Monitoring agents</h2>
        {org.role === "owner" &&
          (sites.length ? <Pair org={org} sites={sites} /> : <AddSite org={org} />)}
      </div>
      {!agents.length && <p className="empty">No agents connected yet.</p>}
      {agents.map((a) => (
        <div className="item" key={a.agent_id}>
          <Server className="item-icon" />
          <div className="grow min-w-0">
            <h3>{a.name}</h3>
            <p>
              {sites.find((s) => s.id === a.site_id)?.name} ·{" "}
              {a.last_seen ? "Last seen " + new Date(a.last_seen).toLocaleString() : "No heartbeat yet"}
            </p>
            {a.heartbeat && (
              <p>
                v{a.heartbeat.version} · {a.heartbeat.queued} queued · {a.heartbeat.dropped} dropped
              </p>
            )}
          </div>
          <State value={a.state} />
          <Button variant="outline" size="sm" onClick={() => choose(a.agent_id)}>
            View
          </Button>
          {org.role === "owner" && !["revoked", "expired"].includes(a.state) && (
            <Action
              title="Revoke agent"
              danger
              description={`Stop future uploads from ${a.name}? Pairing again will require a new code.`}
              task={() => api(`/organizations/${org.id}/agents/${a.agent_id}/revoke`, "POST")}
              trigger={
                <Button size="sm" variant="ghost" className="danger">
                  Revoke
                </Button>
              }
            />
          )}
        </div>
      ))}
    </section>
  )
}

function Role({ role = "viewer" }: { role?: string }) {
  return (
    <label className="field">
      Role
      <Select label="Role" name="role" defaultValue={role}>
        <option value="viewer">Viewer</option>
        <option value="operator">Operator</option>
      </Select>
    </label>
  )
}

function Members({ org }: { org: Organization }) {
  const base = "/organizations/" + org.id
  const members = useResource<{ id: string; email: string; role: string }[]>(base + "/members", 30000)
  const [note, setNote] = useState("")
  return (
    <section className="panel">
      <div className="panel-head">
        <h2>Team members</h2>
        <div className="actions">
          <Action
            title="Revoke invitation"
            trigger={
              <Button variant="outline" size="sm">
                Revoke invitation
              </Button>
            }
            danger
            description="Enter the email of the pending invitation to cancel."
            task={async (data) => {
              await api(base + "/invitations/revoke", "POST", Object.fromEntries(data))
              setNote("Any pending invitation for that address was canceled.")
            }}
          >
            <Field type="email" label="Email address" name="email" maxLength={254} />
          </Action>
          <Action
            title="Invite member"
            description="Send an invitation to a verified LANBridge account."
            trigger={
              <Button>
                <MailPlus />
                Invite member
              </Button>
            }
            task={async (data) => {
              await api(base + "/invitations", "POST", Object.fromEntries(data))
              setNote("Invitation sent to " + data.get("email"))
            }}
          >
            <Field type="email" label="Email address" name="email" maxLength={254} />
            <Role />
          </Action>
        </div>
      </div>
      {note && (
        <p className="feedback" role="status">
          {note}
        </p>
      )}
      {members.error ? (
        <Notice error={members.error} retry={members.refetch} />
      ) : members.isPending ? (
        <Loading />
      ) : (
        members.data.map((m) => {
          const url = base + "/members/" + m.id
          return (
            <div key={m.id} className="item">
              <UserRound className="item-icon" />
              <div className="grow min-w-0">
                <p className="font-semibold text-foreground">{m.email}</p>
                <p className="capitalize">{m.role}</p>
              </div>
              {m.role !== "owner" && (
                <>
                  <Action
                    title="Change role"
                    description={m.email}
                    trigger={
                      <Button size="sm" variant="outline">
                        Change role
                      </Button>
                    }
                    task={(data) => api(url, "PATCH", Object.fromEntries(data))}
                  >
                    <Role role={m.role} />
                  </Action>
                  <Action
                    title="Transfer ownership"
                    description={`Give ${m.email} ownership of ${org.name}? You will become an operator and lose administration access.`}
                    danger
                    trigger={
                      <Button variant="outline" size="sm">
                        Transfer ownership
                      </Button>
                    }
                    task={() => api(base + "/transfer/" + m.id, "POST")}
                  />
                  <Action
                    title="Remove member"
                    description={`Remove ${m.email} from ${org.name}?`}
                    danger
                    trigger={
                      <Button
                        variant="ghost"
                        className="danger"
                        size="icon"
                        aria-label={"Remove " + m.email}
                      >
                        <X />
                      </Button>
                    }
                    task={() => api(url, "DELETE")}
                  />
                </>
              )}
            </div>
          )
        })
      )}
    </section>
  )
}

export function Settings({ org, sites, select }: Props & { select: (id: string) => void }) {
  const owner = org.role === "owner"
  return (
    <div className="stack">
      <section className="panel">
        <div className="panel-head">
          <div className="actions">
            <Building2 size={19} />
            <h2>{org.name}</h2>
            <State value={org.role} />
          </div>
          {owner && (
            <Action
              title="Rename organization"
              trigger={<Button variant="outline">Rename</Button>}
              description="This changes the workspace name for everyone."
              task={(data) => api("/organizations/" + org.id, "PATCH", Object.fromEntries(data))}
            >
              <Field name="name" label="Organization name" defaultValue={org.name} />
            </Action>
          )}
        </div>
        <div className="p-5">
          <Join select={select} />
        </div>
      </section>
      <section className="panel">
        <div className="panel-head">
          <h2>Sites</h2>
          {owner && <AddSite org={org} />}
        </div>
        {!sites.length && <p className="empty">No sites yet.</p>}
        {sites.map((site) => (
          <div className="item" key={site.id}>
            <MapPin className="item-icon" />
            <div>
              <h3>{site.name}</h3>
              <p>{site.timezone}</p>
            </div>
          </div>
        ))}
      </section>
      {owner && <Members org={org} />}
    </div>
  )
}
