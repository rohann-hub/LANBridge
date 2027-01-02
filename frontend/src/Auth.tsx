import { useState } from "react"
import { ArrowRight, Eye, EyeOff, LoaderCircle, LockKeyhole, Mail } from "lucide-react"
import { motion } from "motion/react"
import { account, type Tokens } from "./lib/api"
import { Brand, Field, Notice, Theme } from "./components/shared"
import { Input } from "./components/ui/input"
import { Button } from "./components/ui/button"
import { Terrain } from "./components/Terrain"

const screens = {
  login: ["Welcome back", "Sign in to your LANBridge workspace.", "Sign in"],
  register: ["Create an account", "Use your email to get started with LANBridge.", "Create account"],
  verify: ["Verify your email", "Enter the one-time code sent to your email.", "Verify email"],
  "forgot-password": [
    "Forgot password?",
    "Enter your email to request a reset code.",
    "Send reset code",
  ],
  "reset-password": [
    "Reset password",
    "Enter your email code and choose a new password.",
    "Reset password",
  ],
}
type Screen = keyof typeof screens

export default function Auth({
  onLogin,
  notice,
}: {
  onLogin: (tokens: Tokens) => void
  notice: string
}) {
  const [screen, setScreen] = useState<Screen>("login")
  const [email, setEmail] = useState("")
  const [show, setShow] = useState(false)
  const [error, setError] = useState<Error>()
  const [message, setMessage] = useState(notice)
  const [busy, setBusy] = useState(false)
  const [title, description, submit] = screens[screen]
  const login = screen === "login",
    reset = screen === "reset-password",
    verify = screen === "verify"

  function go(next: Screen, note = "") {
    setScreen(next)
    setShow(false)
    setError(undefined)
    setMessage(note)
  }
  async function send(form: HTMLFormElement) {
    setError(undefined)
    setBusy(true)
    const data = Object.fromEntries(new FormData(form))
    try {
      if (login) {
        onLogin(await account<Tokens>("login", data))
        return
      }
      await account(screen, data)
      if (screen === "register") go("verify")
      else if (screen === "forgot-password") go("reset-password")
      else
        go(
          "login",
          verify ? "Email verified. Sign in to continue." : "Password updated. Sign in to continue.",
        )
    } catch (err) {
      setError(err as Error)
    } finally {
      setBusy(false)
    }
  }
  return (
    <main className="auth">
      <section className="art">
        <Brand />
        <div className="art-copy">
          <p>
            Your network,
            <br />
            <span>in focus.</span>
          </p>
          <div>Monitor devices, track performance and explore network history in one place.</div>
        </div>
        <Terrain />
      </section>
      <section className="auth-panel">
        <div className="auth-toolbar">
          <Brand />
          <Theme />
        </div>
        <motion.form
          key={screen}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.2 }}
          className="auth-form"
          onSubmit={(e) => {
            e.preventDefault()
            void send(e.currentTarget)
          }}
        >
          <h1>{title}</h1>
          <p className="lead">{description}</p>
          {message && (
            <p role="status" className="feedback">
              {message}
            </p>
          )}
          {error && <Notice error={error} />}
          <fieldset disabled={busy}>
            {verify || reset ? (
              <Field
                label={reset ? "Reset code" : "Verification code"}
                name="code"
                autoComplete="one-time-code"
                placeholder="Paste your code"
              />
            ) : (
              <div className="field">
                <label htmlFor="email">Email address</label>
                <div className="input-wrap">
                  <Mail />
                  <Input
                    type="email"
                    id="email"
                    name="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    autoComplete="email"
                    placeholder="you@company.com"
                    required
                  />
                </div>
              </div>
            )}
            {(login || reset || screen === "register") && (
              <div className="field">
                <div className="row">
                  <label htmlFor="password">{reset ? "New password" : "Password"}</label>
                  {login && (
                    <button type="button" className="link" onClick={() => go("forgot-password")}>
                      Forgot password?
                    </button>
                  )}
                </div>
                <div className="input-wrap">
                  <LockKeyhole />
                  <Input
                    id="password"
                    name="password"
                    type={show ? "text" : "password"}
                    autoComplete={login ? "current-password" : "new-password"}
                    placeholder={login ? "Enter your password" : "At least 12 characters"}
                    required
                    minLength={12}
                    maxLength={128}
                  />
                  <button
                    type="button"
                    onClick={() => setShow(!show)}
                    aria-label={show ? "Hide password" : "Show password"}
                  >
                    {show ? <EyeOff /> : <Eye />}
                  </button>
                </div>
              </div>
            )}
            <Button className="w-full" size="lg" aria-label={submit} aria-busy={busy}>
              {busy ? (
                <LoaderCircle className="animate-spin" />
              ) : (
                <>
                  {submit}
                  <ArrowRight />
                </>
              )}
            </Button>
            {login ? (
              <div className="prompt">
                Don’t have an account?{" "}
                <button type="button" className="link" onClick={() => go("register")}>
                  Create account
                </button>
              </div>
            ) : (
              <div className="prompt">
                {screen === "register" && (
                  <button type="button" className="link" onClick={() => go("verify")}>
                    I have a verification code
                  </button>
                )}
                {verify && (
                  <button type="button" className="link" onClick={() => go("register")}>
                    Request another code
                  </button>
                )}
                {screen === "forgot-password" && (
                  <button type="button" className="link" onClick={() => go("reset-password")}>
                    I have a reset code
                  </button>
                )}
                <button type="button" className="link" onClick={() => go("login")}>
                  Back to sign in
                </button>
              </div>
            )}
          </fieldset>
        </motion.form>
      </section>
    </main>
  )
}
