import { test } from "node:test"
import assert from "node:assert/strict"
import { api, cache, logout, startSession } from "../src/lib/api.ts"

const tokens = { access_token: "old", refresh_token: "single" }
test("concurrent 401s share a single rotation and retry with the new token", async (t) => {
  let rotations = 0
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    if (url === "/api/v1/auth/refresh") {
      rotations++
      assert.equal(init.body, JSON.stringify({ refresh_token: "single" }))
      return Response.json({ access_token: "fresh", refresh_token: "next" })
    }
    const valid = new Headers(init.headers).get("Authorization") === "Bearer fresh"
    return Response.json({ ok: valid }, { status: valid ? 200 : 401 })
  })
  startSession(tokens, () => assert.fail())
  assert.deepEqual(await Promise.all([api("/auth/me"), api("/organizations")]), [
    { ok: true },
    { ok: true },
  ])
  assert.equal(rotations, 1)
})
test("a rejected session clears private data, 403 does not refresh", async (t) => {
  let ended = false,
    status = 403
  const mock = t.mock.method(globalThis, "fetch", async () =>
    Response.json({ detail: "Rejected" }, { status }),
  )
  startSession(tokens, () => {
    ended = true
  })
  cache.setQueryData(["private"], 1)
  await assert.rejects(api("/organizations"), { status: 403 })
  assert.equal(mock.mock.callCount(), 1)
  assert.equal(ended, false)
  status = 401
  await assert.rejects(api("/organizations"), { status: 401 })
  assert.equal(ended, true)
  assert.equal(cache.getQueryData(["private"]), undefined)
  await assert.rejects(api("/organizations"), /Sign in/)
})
test("network failure never leaves a local login or claims a server logout", async (t) => {
  t.mock.method(globalThis, "fetch", async () => {
    throw Error("offline")
  })
  let message = ""
  startSession(tokens, (m) => {
    message = m
  })
  await logout(true)
  assert.match(message, /locally/)
  await assert.rejects(api("/organizations"), /Sign in/)
})
