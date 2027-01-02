import { isValidElement, useState, type ReactNode, type ReactElement } from "react"
import { Check, Copy, LoaderCircle } from "lucide-react"
import { cache } from "../lib/api"
import { Button } from "./ui/button"
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogTitle,
  DialogTrigger,
  DialogClose,
} from "./ui/dialog"
import { Notice } from "./shared"

type Props = {
  title: string
  description: string
  children?: ReactNode
  trigger?: ReactElement
  submit?: string
  danger?: boolean
  task: (data: FormData) => Promise<void | ReactElement>
}

export function Action({ title, description, children, trigger, submit, danger, task }: Props) {
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<Error>()
  const [result, setResult] = useState<ReactElement>()
  async function perform(form: HTMLFormElement) {
    if (busy) return
    setBusy(true)
    setError(undefined)
    try {
      const view = await task(new FormData(form))
      if (isValidElement(view)) setResult(view)
      else {
        setOpen(false)
        void cache.invalidateQueries()
      }
    } catch (e) {
      setError(e as Error)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Dialog
      open={open}
      onOpenChange={(v) => {
        if (!busy) {
          if (result) void cache.invalidateQueries()
          setOpen(v)
          setError(undefined)
          setResult(undefined)
        }
      }}
    >
      <DialogTrigger asChild>{trigger ?? <Button>{title}</Button>}</DialogTrigger>
      <DialogContent showCloseButton={!busy}>
        <DialogTitle className="pr-6">{title}</DialogTitle>
        <DialogDescription>{description}</DialogDescription>
        {result ?? (
          <form
            className="stack"
            onSubmit={(e) => {
              e.preventDefault()
              void perform(e.currentTarget)
            }}
          >
            {children}
            {error && <Notice error={error} />}
            <div className="actions justify-end">
              <DialogClose asChild>
                <Button disabled={busy} type="button" variant="outline">
                  Cancel
                </Button>
              </DialogClose>
              <Button disabled={busy} variant={danger ? "destructive" : "default"}>
                {busy && <LoaderCircle className="animate-spin" />}
                {submit ?? title}
              </Button>
            </div>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}

export function PairCode({ code, expires }: { code: string; expires: string }) {
  const [message, setMessage] = useState("")
  return (
    <div className="stack" role="status">
      <p>
        On the agent computer, run <code>lanbridge-agent pair</code> and paste this private code. It
        expires at {new Date(expires).toLocaleTimeString()}.
      </p>
      <code className="pair-code">{code}</code>
      <Button
        onClick={async () => {
          try {
            await navigator.clipboard.writeText(code)
            setMessage("Copied")
          } catch {
            setMessage("Select the code above and copy it manually.")
          }
        }}
      >
        {message === "Copied" ? <Check /> : <Copy />}
        {message || "Copy code"}
      </Button>
    </div>
  )
}
