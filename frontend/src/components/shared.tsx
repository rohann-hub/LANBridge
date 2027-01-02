import { useState, type ReactNode } from "react"
import { AlertCircle, ChevronDown, LoaderCircle, Moon, Sun } from "lucide-react"
import { Button } from "./ui/button"
import { Input } from "./ui/input"

export function Brand() {
  return (
    <div className="brand">
      <img src="/mark.svg" alt="" width="34" height="34" />
      LANBridge
    </div>
  )
}

export function Theme() {
  const [dark, setDark] = useState(document.documentElement.classList.contains("dark"))
  return (
    <Button
      variant="outline"
      size="icon"
      aria-label={dark ? "Use light theme" : "Use dark theme"}
      onClick={() => {
        document.documentElement.classList.toggle("dark", !dark)
        setDark(!dark)
        localStorage.setItem("theme", dark ? "light" : "dark")
      }}
    >
      {dark ? <Sun /> : <Moon />}
    </Button>
  )
}

export function Notice({ error, retry }: { error: Error; retry?: () => void }) {
  return (
    <div role="alert" className="notice">
      <AlertCircle size={17} />
      <span>{error.message}</span>
      {retry && (
        <Button variant="outline" size="sm" onClick={retry}>
          Retry
        </Button>
      )}
    </div>
  )
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div role="status" className="loading">
      <LoaderCircle size={18} className="animate-spin" />
      {label}
    </div>
  )
}

export function Field({ label, ...props }: React.ComponentProps<typeof Input> & { label: string }) {
  return (
    <label className="field">
      {label}
      <Input required maxLength={120} {...props} />
    </label>
  )
}

export function Select({
  label,
  children,
  ...props
}: React.ComponentProps<"select"> & { label: string; children: ReactNode }) {
  return (
    <div className="select">
      <select aria-label={label} {...props}>
        {children}
      </select>
      <ChevronDown aria-hidden size={15} />
    </div>
  )
}

export function State({ value }: { value: string }) {
  return (
    <span className="status" data-state={value}>
      {value}
    </span>
  )
}
