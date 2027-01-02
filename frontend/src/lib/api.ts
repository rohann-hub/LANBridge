import { QueryClient, useQuery } from "@tanstack/react-query"

export class ApiError extends Error {
  status: number
  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

export const cache = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      staleTime: 5000,
      gcTime: 60000,
      refetchOnReconnect: "always",
      refetchOnWindowFocus: "always",
      networkMode: "online",
    },
  },
})

export type Tokens = { access_token: string; refresh_token: string }
type Session = { tokens: Tokens; rotating?: Promise<void>; end: (message: string) => void }
let session: Session | undefined

export function startSession(tokens: Tokens, end: (message: string) => void) {
  session = { tokens, end }
}

function clearSession(current: Session, message = "Session ended. Sign in to continue.") {
  if (session !== current) return
  session = undefined
  cache.clear()
  current.end(message)
}

async function send<T>(path: string, method: string, data?: unknown, token?: string): Promise<T> {
  const headers = new Headers()
  if (token) headers.set("Authorization", "Bearer " + token)
  if (data !== undefined) headers.set("Content-Type", "application/json")
  const response = await fetch("/api/v1" + path, {
    method,
    headers,
    body: JSON.stringify(data),
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(15000),
  }).catch(() => {
    throw new ApiError(0, "Cannot reach LANBridge. Check your connection and try again.")
  })
  if (response.status === 204) return undefined as T
  const json = await response.json().catch(() => null)
  if (!response.ok) {
    const detail = json?.detail
    const field = Array.isArray(detail) ? detail[0]?.loc?.[1] : undefined
    const guidance: Record<string, string> = {
      address: "Use a private IPv4 address or 127.0.0.1.",
      timezone: "Use an IANA time zone such as Asia/Kolkata.",
      name: "Enter a name between 1 and 120 characters.",
      email: "Enter a valid email address.",
      code: "Check the code and try again.",
    }
    const message =
      response.status === 429
        ? "Too many attempts. Try again in one minute."
        : typeof detail === "string"
          ? detail
          : response.status === 422
            ? (guidance[field] ?? "Check the submitted fields and try again.")
            : "Service unavailable. Please try again."
    throw new ApiError(response.status, message)
  }
  if (json === null) throw new ApiError(502, "Unexpected response from the API.")
  return json
}

export function account<T>(action: string, data: unknown) {
  return send<T>("/auth/" + action, "POST", data)
}

export async function api<T = void>(path: string, method = "GET", data?: unknown): Promise<T> {
  const current = session
  if (!current) throw new ApiError(401, "Sign in to continue.")
  const original = current.tokens
  try {
    return await send<T>(path, method, data, original.access_token)
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 401 || current !== session) throw err
    // Refresh tokens are single-use. Share the rotation across concurrent chart requests.
    try {
      if (current.tokens === original) {
        current.rotating ??= account<Tokens>("refresh", { refresh_token: original.refresh_token })
          .then((tokens) => {
            current.tokens = tokens
          })
          .finally(() => {
            current.rotating = undefined
          })
        await current.rotating
      }
      if (current !== session) throw err
      return await send<T>(path, method, data, current.tokens.access_token)
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) clearSession(current)
      throw error
    }
  }
}

export async function logout(all = false) {
  const current = session
  if (!current) return
  try {
    await api(all ? "/auth/logout-all" : "/auth/logout", "POST")
    clearSession(current, all ? "Signed out everywhere." : "Signed out.")
  } catch {
    clearSession(
      current,
      "Signed out locally. Could not confirm server sign-out. Sign in and retry to end all sessions.",
    )
  }
}

export function useResource<T>(path: string, interval: number | false = false) {
  return useQuery({ queryKey: [path], queryFn: () => api<T>(path), refetchInterval: interval })
}
