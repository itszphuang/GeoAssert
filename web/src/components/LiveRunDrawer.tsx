import { useEffect, useRef, useState } from 'react'
import valid from '../types/event.validator'
import type { TraceCase } from '../types/trace'
import { verify } from '../data'
import { ChevronDown, X } from 'lucide-react'

async function frames(response: Response, handle: (value: unknown) => void) {
  if (!response.ok || !response.body) throw Error('Service refused request')
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  while (true) {
    const { value, done } = await reader.read()
    if (done) break
    buffer += value
    const chunks = buffer.split(/\r?\n\r?\n/)
    buffer = chunks.pop()!
    for (const chunk of chunks) {
      const text = chunk
        .split(/\r?\n/)
        .filter((s) => s.startsWith('data:'))
        .map((s) => s.slice(5).trimStart())
        .join('\n')
      if (text) handle(JSON.parse(text))
    }
  }
  if (buffer.trim()) throw Error('Interrupted stream')
}

type Health = { providers: string[]; token: string; reason: string }
export default function LiveRunDrawer({
  show,
  close,
  load,
}: {
  show: boolean
  close: () => void
  load: (t: TraceCase) => void
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const submitting = useRef(false)
  const [health, set] = useState<Health>(),
    [provider, pick] = useState('mock')
  const [note, write] = useState('Drill a 12 mm through bore.')
  const [log, update] = useState<string[]>([]),
    [busy, run] = useState(false),
    [rid, id] = useState('')
  const [trace, save] = useState<TraceCase>()
  useEffect(() => {
    if (show) dialog.current?.showModal()
    else dialog.current?.close()
  }, [show])
  useEffect(() => {
    fetch('/api/health')
      .then((r) => r.json())
      .then(set)
      .catch(() => update(['Service unavailable.']))
  }, [])
  const action = (path: string, body: unknown) =>
    fetch('/api/' + path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Studio-Token': health!.token },
      body: JSON.stringify(body),
    })
  async function submit() {
    if (submitting.current || !health) return
    submitting.current = true
    run(true)
    update([])
    save(undefined)
    id('')
    let seq = 0,
      active = '',
      complete = false
    function got(input: unknown) {
      if (!valid(input) || input.seq !== seq + 1 || (active && input.run_id !== active))
        throw Error('Invalid stream')
      active = input.run_id
      id(active)
      seq = input.seq
      update((old) => [
        ...old,
        input.seq +
          ' · ' +
          input.type.replaceAll('_', ' ') +
          (input.type === 'step_executed' ? ' · ' + input.data.step.label : ''),
      ])
      if (input.type === 'run_complete') {
        save(verify(input.data.trace))
        complete = true
      }
      if (input.type === 'cancelled' || input.type === 'error') complete = true
    }
    try {
      try {
        const response = await action('run', {
          provider_id: provider,
          model: 'mock-v1',
          prompt: note,
          max_repairs: 3,
          request_id: crypto.randomUUID(),
        })
        const ticket = response.headers.get('X-Run-Id')
        if (response.ok && ticket && /^[0-9a-f]{32}$/.test(ticket)) {
          active = ticket
          id(active)
        }
        await frames(response, got)
      } catch {
        if (!active) throw Error()
      }
      if (active && !complete) await frames(await fetch('/api/runs/' + active + '/events?after=' + seq), got)
      if (!complete) throw Error()
    } catch {
      update((old) => [...old, 'Run interrupted. No automatic resubmission.'])
    } finally {
      submitting.current = false
      run(false)
    }
  }
  return (
    <dialog
      ref={dialog}
      aria-label="Local Studio"
      onCancel={close}
      onClick={(e) => {
        if (e.target === dialog.current) close()
      }}
    >
      <div className="strip">
        <b>Local Studio</b>
        <button aria-label="Close" onClick={close}>
          <X />
        </button>
      </div>
      <div className="drawer">
        <p>{health?.reason ?? 'Checking service…'}</p>
        {!!health?.providers.length && (
          <>
            <label>
              Provider
              <span className="providerField">
                <select value={provider} onChange={(e) => pick(e.target.value)}>
                  {health.providers.map((p) => (
                    <option key={p}>{p}</option>
                  ))}
                </select>
                <ChevronDown aria-hidden="true" />
              </span>
            </label>
            <label>
              Plate requirement
              <textarea maxLength={2000} value={note} onChange={(e) => write(e.target.value)} />
            </label>
            <small>
              The local mock reads the first whole diameter in mm, from 4 to 20. It uses 10 mm by default. The
              plate is fixed at 48 × 32 × 8 mm.
            </small>
            <button className="primary" disabled={busy || !note.trim()} onClick={submit}>
              Run example
            </button>
            {busy && (
              <button
                className="outline"
                disabled={!rid}
                onClick={() => action('runs/' + rid + '/cancel', {})}
              >
                Cancel
              </button>
            )}
          </>
        )}
        <pre aria-live="polite">{log.join('\n')}</pre>
        {trace && (
          <button
            className="primary"
            onClick={() => {
              load(trace)
              close()
            }}
          >
            Inspect local result
          </button>
        )}
      </div>
    </dialog>
  )
}
