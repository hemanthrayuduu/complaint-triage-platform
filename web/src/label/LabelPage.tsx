import { useCallback, useEffect, useRef, useState } from 'react'
import { PRODUCTS, press, start, type Draft, type Suggestion } from './keys'

type Complaint = { id: number; received: string; text: string; blind: boolean; suggestion: Suggestion | null }
type State = { done: number; total: number; blind: number; waiting_for_suggestions: boolean; complaint: Complaint | null }

async function ask(path: string, body?: unknown): Promise<State> {
  const reply = await fetch(`/api/labels${path}`, {
    method: path === '/next' ? 'GET' : 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!reply.ok) throw new Error(`The label was not saved (error ${reply.status}).`)
  return reply.json()
}

export function LabelPage() {
  const [state, setState] = useState<State>()
  const [draft, setDraft] = useState<Draft>(start(null))
  const [problem, setProblem] = useState('')
  const busy = useRef(false)
  const reading = useRef<HTMLElement>(null)

  const load = useCallback(async (work: Promise<State>) => {
    busy.current = true
    try {
      const next = await work
      setState(next)
      setDraft(start(next.complaint?.suggestion ?? null))
      setProblem('')
      reading.current?.scrollTo(0, 0)
    } catch (error) {
      setProblem(error instanceof TypeError ? 'The label server is not running.' : (error as Error).message)
    } finally {
      busy.current = false
    }
  }, [])

  useEffect(() => void load(ask('/next')), [load])

  const complaint = state?.complaint
  const act = useCallback(
    (key: string) => {
      if (busy.current) return
      const { draft: next, action } = press(draft, key)
      if (action === 'undo') return void load(ask('/undo', {}))
      if (!complaint) return
      if (action === 'save') return void load(ask('', { id: complaint.id, ...next }))
      setDraft(next)
    },
    [draft, complaint, load],
  )

  useEffect(() => {
    const listen = (event: KeyboardEvent) => {
      if (event.metaKey || event.ctrlKey || event.altKey || event.repeat) return
      if (event.key === 'Enter') event.preventDefault() // a focused button must not be pressed as well
      act(event.key)
    }
    window.addEventListener('keydown', listen)
    return () => window.removeEventListener('keydown', listen)
  }, [act])

  if (!state) return <p className="message">{problem || 'Loading…'}</p>

  return (
    <div className="page">
      <header>
        <strong>
          {state.done} of {state.total}
        </strong>
        <progress value={state.done} max={state.total} aria-label="Labeled so far" />
        <span>
          {complaint?.blind
            ? `First ${state.blind}: no suggestion, so your answers can check the AI`
            : complaint
              ? 'The AI’s suggestion is filled in. Change it when it is wrong.'
              : ''}
        </span>
      </header>
      {problem && <p className="problem">{problem}</p>}
      {!complaint ? (
        <p className="message">
          {state.waiting_for_suggestions
            ? `The first ${state.blind} are done. The rest need the AI’s suggestions first.`
            : 'All complaints are labeled.'}
        </p>
      ) : (
        <main>
          <article ref={reading} tabIndex={0} aria-label="Complaint text">
            <time>{complaint.received}</time>
            {complaint.text.split(/\n+/).map((part, n) => (
              <p key={n}>{part}</p>
            ))}
          </article>
          <aside>
            <h2>What is it about?</h2>
            {[...PRODUCTS, { id: null, name: 'The text does not say' }].map(({ id, name }, n) => {
              const key = String((n + 1) % 10)
              return (
                <button key={key} aria-pressed={draft.product === id} onClick={() => act(key)}>
                  <kbd>{key}</kbd> {name}
                </button>
              )
            })}
            <h2>Must a person read it?</h2>
            <button className="risky" aria-pressed={draft.risky} onClick={() => act('r')}>
              <kbd>R</kbd> {draft.risky ? 'Risky' : 'Not risky'}
            </button>
            <p className="hint">Fraud, legal action, hardship, or someone at risk.</p>
            <div className="finish">
              <button className="save" disabled={draft.product === undefined} onClick={() => act('Enter')}>
                Save and next <kbd>Enter</kbd>
              </button>
              <button onClick={() => act('u')}>
                Undo <kbd>U</kbd>
              </button>
            </div>
          </aside>
        </main>
      )}
    </div>
  )
}
