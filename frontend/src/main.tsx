import { Component, type ReactNode, lazy, Suspense, useState } from "react"
import { createRoot } from "react-dom/client"
import { QueryClientProvider } from "@tanstack/react-query"
import { MotionConfig } from "motion/react"
import Auth from "./Auth"
import { cache, startSession } from "./lib/api"
import { Loading } from "./components/shared"
import "./styles.css"

const Dashboard = lazy(() => import("./Dashboard"))
if (localStorage.getItem("theme") === "dark") document.documentElement.classList.add("dark")

class WorkspaceBoundary extends Component<{ children: ReactNode }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    if (!this.state.failed) return this.props.children
    return (
      <main className="onboarding" role="alert">
        <h1>Couldn’t display the workspace</h1>
        <p>Check your connection, then reload and sign in again.</p>
        <button className="link" onClick={() => location.reload()}>
          Reload LANBridge
        </button>
      </main>
    )
  }
}

function App() {
  const [signedIn, setSignedIn] = useState(false)
  const [notice, setNotice] = useState("")
  if (!signedIn)
    return (
      <Auth
        notice={notice}
        onLogin={(tokens) => {
          startSession(tokens, (message) => {
            setSignedIn(false)
            setNotice(message)
          })
          setSignedIn(true)
        }}
      />
    )
  return (
    <WorkspaceBoundary>
      <Suspense fallback={<Loading label="Opening workspace…" />}>
        <Dashboard />
      </Suspense>
    </WorkspaceBoundary>
  )
}
createRoot(document.getElementById("root")!).render(
  <MotionConfig reducedMotion="user">
    <QueryClientProvider client={cache}>
      <App />
    </QueryClientProvider>
  </MotionConfig>,
)
