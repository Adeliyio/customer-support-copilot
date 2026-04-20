import { useCallback, useRef, useState } from 'react'
import type { Classification, FinalPayload, RetrievedChunk } from '../api'
import { API_BASE } from '../api'

export type StreamState = {
  classification: Classification | null
  retrieved: RetrievedChunk[]
  tokens: string
  final: FinalPayload | null
  guardrails: { safe: boolean; flags: string[] } | null
  inProgress: boolean
  error: string | null
}

const initial: StreamState = {
  classification: null,
  retrieved: [],
  tokens: '',
  final: null,
  guardrails: null,
  inProgress: false,
  error: null,
}

/**
 * The backend exposes an SSE POST endpoint (/tickets/process) which the
 * native EventSource cannot invoke (EventSource is GET-only).
 * We therefore use fetch() with a streaming response reader.
 */
export function useTicketStream() {
  const [state, setState] = useState<StreamState>(initial)
  const abortRef = useRef<AbortController | null>(null)

  const start = useCallback(async (text: string, ticketId?: string) => {
    if (abortRef.current) abortRef.current.abort()
    const ctrl = new AbortController()
    abortRef.current = ctrl
    setState({ ...initial, inProgress: true })

    try {
      const res = await fetch(`${API_BASE}/tickets/process`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ text, ticket_id: ticketId }),
        signal: ctrl.signal,
      })
      if (!res.ok || !res.body) throw new Error(`HTTP ${res.status}`)

      const reader = res.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })

        // SSE frames are separated by double newlines.
        const frames = buffer.split('\n\n')
        buffer = frames.pop() ?? ''

        for (const frame of frames) {
          const lines = frame.split('\n')
          let event = 'message'
          const dataParts: string[] = []
          for (const line of lines) {
            if (line.startsWith('event:')) event = line.slice(6).trim()
            else if (line.startsWith('data:')) {
              // SSE spec: optional single space after ':' is stripped; preserve the rest verbatim.
              dataParts.push(line.startsWith('data: ') ? line.slice(6) : line.slice(5))
            }
          }
          const data = dataParts.join('\n')
          if (!data && event !== 'token') continue
          handleEvent(event, data, setState)
        }
      }
      setState((s) => ({ ...s, inProgress: false }))
    } catch (err: any) {
      if (err?.name === 'AbortError') return
      setState((s) => ({ ...s, inProgress: false, error: String(err) }))
    }
  }, [])

  const stop = useCallback(() => {
    abortRef.current?.abort()
  }, [])

  return { ...state, start, stop }
}

function handleEvent(
  event: string,
  data: string,
  setState: React.Dispatch<React.SetStateAction<StreamState>>,
) {
  switch (event) {
    case 'classification':
      try {
        setState((s) => ({ ...s, classification: JSON.parse(data) }))
      } catch {
        /* ignore */
      }
      break
    case 'retrieved':
      try {
        setState((s) => ({ ...s, retrieved: JSON.parse(data) }))
      } catch {
        /* ignore */
      }
      break
    case 'token':
      setState((s) => ({ ...s, tokens: s.tokens + data }))
      break
    case 'guardrails':
      try {
        const gr = JSON.parse(data)
        setState((s) => ({
          ...s,
          guardrails: { safe: gr.safe, flags: gr.flags ?? [] },
          tokens: gr.revised_response ? gr.revised_response : s.tokens,
        }))
      } catch {
        /* ignore */
      }
      break
    case 'final':
      try {
        setState((s) => ({ ...s, final: JSON.parse(data) }))
      } catch {
        /* ignore */
      }
      break
    case 'done':
      setState((s) => ({ ...s, inProgress: false }))
      break
  }
}
