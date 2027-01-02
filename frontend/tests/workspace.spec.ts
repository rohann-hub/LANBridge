import { test, expect, type Page } from "@playwright/test"
import AxeBuilder from "@axe-core/playwright"
import { randomUUID } from "node:crypto"
import { readFileSync, readdirSync } from "node:fs"
import { join, isAbsolute } from "node:path"

const outbox = process.env.LANBRIDGE_OUTBOX
if (
  !outbox ||
  !isAbsolute(outbox) ||
  !/^http:\/\/(localhost|127\.0\.0\.1):\d+$/.test(process.env.LANBRIDGE_API ?? "")
) {
  throw Error(
    "Use a disposable local API. Set LANBRIDGE_API and an absolute LANBRIDGE_OUTBOX matching that API.",
  )
}

async function mail(email: string, purpose: string) {
  let code = ""
  await expect
    .poll(() => {
      for (const file of readdirSync(outbox!)) {
        if (!file.endsWith(".eml")) continue
        const data = readFileSync(join(outbox!, file), "utf8")
        if (data.includes("To: " + email) && data.includes("Subject: LANBridge " + purpose + " code")) {
          code = data.match(/^[\w-]{43}$/m)?.[0] ?? ""
          if (code) return true
        }
      }
      return false
    })
    .toBe(true)
  return code
}

async function audit(page: Page) {
  await page.evaluate(() => document.fonts.ready)
  await page.evaluate(() =>
    Promise.allSettled(
      document
        .getAnimations()
        .filter((a) => a.effect?.getTiming().iterations !== Infinity)
        .map((a) => a.finished),
    ),
  )
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
    .analyze()
  expect
    .soft(result.violations.map((v) => [v.id, v.nodes.map((n) => [n.target, n.failureSummary])]))
    .toEqual([])
  expect.soft(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true)
}

function button(page: Page, name: string) {
  return page.getByRole("button", { name, exact: true })
}

async function register(page: Page) {
  const email = "web-" + randomUUID() + "@example.com",
    password = randomUUID()
  await page.goto("/")
  await button(page, "Create account").click()
  await page.getByLabel("Email address").fill(email)
  await page.getByLabel("Password", { exact: true }).fill(password)
  await button(page, "Create account").click()
  await page.getByLabel("Verification code").fill(await mail(email, "verify"))
  await button(page, "Verify email").click()
  await page.getByLabel("Password", { exact: true }).fill(password)
  await button(page, "Sign in").click()
  await expect(button(page, "Create organization")).toBeVisible()
  return email
}

async function action(page: Page, name: string, fields: Record<string, string>, submit = name) {
  await button(page, name).click()
  const dialog = page.getByRole("dialog")
  for (const [label, value] of Object.entries(fields))
    await dialog.getByLabel(label, { exact: true }).fill(value)
  await dialog.getByRole("button", { name: submit, exact: true }).click()
}

test("sign in, keyboard controls and password recovery", async ({ page }) => {
  await page.goto("/")
  await page.keyboard.press("Tab")
  await expect(button(page, "Use dark theme")).toBeFocused()
  await audit(page)
  await page.setViewportSize({ width: 360, height: 800 })
  await page.emulateMedia({ reducedMotion: "reduce" })
  await button(page, "Use dark theme").click()
  await audit(page)
  const email = await register(page)
  await button(page, "Sign out").click()
  await button(page, "Forgot password?").click()
  await page.getByLabel("Email address").fill(email)
  await button(page, "Send reset code").click()
  await page.getByLabel("Reset code").fill(await mail(email, "reset"))
  const next = randomUUID()
  await page.getByLabel("New password").fill(next)
  await button(page, "Reset password").click()
  await page.getByLabel("Password", { exact: true }).fill(next)
  await button(page, "Sign in").click()
  await expect(button(page, "Create organization")).toBeVisible()
})

test("provision, monitor, reconnect, delegate read access and archive", async ({
  page,
  request,
  browser,
}) => {
  const errors: string[] = []
  page.on("pageerror", (e) => errors.push(e.message))
  await page.setViewportSize({ width: 1440, height: 960 })
  await register(page)
  await button(page, "Create organization").click()
  await expect(page.getByLabel("Organization name")).toBeFocused()
  await audit(page)
  await page.keyboard.press("Escape")
  await expect(page.getByRole("dialog")).toHaveCount(0)
  await expect(button(page, "Create organization")).toBeFocused()
  await action(page, "Create organization", { "Organization name": "Northstar" })
  await action(page, "Add site", { "Site name": "Main office" })
  await button(page, "Connect agent").click()
  await action(page, "Pair agent", { "Agent name": "Workstation" }, "Generate code")
  const code = await page.locator(".pair-code").innerText()
  const enrolled = await request.post("/api/v1/agent/enroll", { data: { code } })
  expect(enrolled.status()).toBe(201)
  const headers = { Authorization: "Bearer " + (await enrolled.json()).token }
  await page.keyboard.press("Escape")
  await button(page, "View").click()
  await action(page, "Add device", { "Device name": "Laptop", "IP address": "invalid" })
  await expect(page.getByRole("alert")).toContainText("Use a private IPv4 address")
  await page.getByLabel("IP address").fill("127.0.0.1")
  await page.getByRole("dialog").getByRole("button", { name: "Add device" }).click()
  const device = page.getByRole("button", { name: /Laptop/ })
  await expect(device).toBeVisible()
  const config = await request.get("/api/v1/agent/config", { headers })
  const { devices, revision } = await config.json()
  const { device_id, address } = devices[0]
  // Supply observations through the real agent protocol, independent of OS ping permissions.
  const now = Date.now() - 2000
  for (let i = 110; i >= 0; i--) {
    if (i > 68 && i < 76) continue
    const data = {
      batch_id: randomUUID(),
      observed_at: new Date(now - i * 30000).toISOString(),
      revision,
      host: {
        cpu_pct: Math.round(38 + 14 * Math.cos(i / 4) + 9 * Math.sin(i * 1.2) + 6 * Math.cos(i)),
        memory_pct: 62,
        disk_pct: 21,
      },
      checks: [{ device_id, address, sent: 3, replies: 3, latency_ms: 1.2, loss_pct: 0 }],
    }
    const upload = await request.post("/api/v1/agent/batches", { headers, data })
    expect(upload.status()).toBe(201)
  }
  const beat = await request.post("/api/v1/agent/heartbeat", {
    headers,
    data: { version: "0.3.0", revision, queued: 0, dropped: 0, last_poll: null, last_upload: null },
  })
  expect(beat.ok()).toBe(true)
  await button(page, "Refresh readings").click()
  await expect(page.locator("canvas").first()).toBeVisible()
  await expect(page.locator(".device-row .status")).toHaveText("Reachable")
  await audit(page)
  await button(page, "Use dark theme").click()
  await audit(page)
  await page.setViewportSize({ width: 390, height: 844 })
  await audit(page)
  for (const width of [320, 768, 1024, 390]) {
    await page.setViewportSize({ width, height: 844 })
    expect
      .soft(
        await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth),
        "width " + width,
      )
      .toBe(true)
  }
  for (const metric of ["memory_pct", "disk_pct", "cpu_pct"]) {
    await page.getByLabel("Metric", { exact: true }).selectOption(metric)
    await expect(page.locator(".history .stats")).toContainText("104 samples")
  }
  await button(page, "Show data table").click()
  await expect(page.locator(".history-table tbody tr")).toHaveCount(104)
  await button(page, "Show chart").click()
  for (const range of ["24h", "7d", "30d", "1y"]) {
    await button(page, range).click()
    await expect(async () => {
      if (await page.getByText("No readings for this range.").isVisible())
        await button(page, "Refresh readings").click()
      await expect(page.locator("canvas").first()).toBeVisible({ timeout: 2000 })
    }).toPass({ timeout: 35000 })
  }
  await page.getByLabel("Search devices").fill("missing")
  await expect(device).toHaveCount(0)
  await page.getByLabel("Search devices").fill("127.")
  await page.getByLabel("Device status").selectOption("Reachable")
  await device.click()
  await expect(page.getByLabel("Metric", { exact: true })).toHaveValue("latency_ms")
  for (const metric of ["in_bps", "out_bps"]) {
    await page.getByLabel("Metric", { exact: true }).selectOption(metric)
    await expect(page.getByText(/need two valid SNMP samples/)).toBeVisible()
  }
  for (const metric of ["sent", "replies", "loss_pct"]) {
    await page.getByLabel("Metric", { exact: true }).selectOption(metric)
    await expect(page.locator(".history .stats")).toContainText("104 samples")
  }
  await expect(page.locator(".history .stats")).toContainText("0%")
  await audit(page)
  await page.context().setOffline(true)
  await expect(page.getByText(/Offline\./)).toBeVisible()
  const upload = await request.post("/api/v1/agent/batches", {
    headers,
    data: {
      batch_id: randomUUID(),
      revision,
      observed_at: new Date(Date.now() - 500).toISOString(),
      host: { cpu_pct: 20, memory_pct: 60, disk_pct: 33 },
      checks: [{ device_id, address, sent: 3, replies: 0, latency_ms: null, loss_pct: 100 }],
    },
  })
  expect(upload.status()).toBe(201)
  await page.context().setOffline(false)
  await expect(page.locator(".device-summary .status")).toHaveText("Unreachable")
  await expect(page.locator(".history .stats")).toContainText("105 samples")
  await expect(page.getByLabel("Metric", { exact: true })).toHaveValue("loss_pct")
  await button(page, "Organization").click()
  const viewerContext = await browser.newContext({ baseURL: "http://127.0.0.1:4173" })
  const viewer = await viewerContext.newPage()
  const email = await register(viewer)
  await action(page, "Invite member", { "Email address": email })
  await action(viewer, "Join organization", { "Invitation code": await mail(email, "invite") })
  await expect(viewer.locator(".device-row .status")).toHaveText("Unreachable")
  await expect(button(viewer, "Add device")).toHaveCount(0)
  await action(viewer, "Sign out everywhere", {})
  await expect(button(viewer, "Sign in")).toBeVisible()
  await viewerContext.close()
  await button(page, "Devices").click()
  await device.click()
  await action(page, "Edit device", { "Device name": "Local PC" })
  await expect(page.getByRole("heading", { name: "Local PC" })).toBeVisible()
  await action(page, "Archive", {}, "Archive device")
  await expect(page.getByText("No devices assigned to this agent.")).toBeVisible()
  await button(page, "Agents").click()
  await action(page, "Revoke", {}, "Revoke agent")
  await expect(page.locator(".status")).toHaveText("revoked")
  await button(page, "Sign out").click()
  await expect(button(page, "Sign in")).toBeVisible()
  expect(errors).toEqual([])
})
test("workspace selection isolates site lists and owner actions", async ({ page }) => {
  await register(page)
  await action(page, "Create organization", { "Organization name": "First team" })
  await action(page, "Add site", { "Site name": "Main lab" })
  await button(page, "Organization").click()
  await expect(page.getByText("Main lab")).toBeVisible()
  await action(page, "Create organization", { "Organization name": "Second team" })
  const workspace = page.getByLabel("Workspace", { exact: true })
  await expect(workspace.locator("option:checked")).toHaveText("Second team")
  await button(page, "Organization").click()
  await expect(page.getByText("No sites yet.")).toBeVisible()
  await action(page, "Rename", { "Organization name": "Remote team" }, "Rename organization")
  await expect(workspace.locator("option:checked")).toHaveText("Remote team")
  await workspace.selectOption({ label: "First team" })
  await button(page, "Organization").click()
  await expect(page.getByText("Main lab")).toBeVisible()
  await page.reload()
  await expect(button(page, "Sign in")).toBeVisible()
  expect(await page.evaluate(() => Object.keys(localStorage).filter((k) => k !== "theme"))).toEqual([])
})
