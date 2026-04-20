import { useState } from 'react'
import { API_BASE } from '../api'

type Props = {
  ticketId: string
  suggestion: string
  editedValue: string
  disabled?: boolean
  onComplete?: () => void
}

type Action = 'accepted' | 'edited' | 'rejected' | 'escalated'

export default function FeedbackWidget({
  ticketId,
  suggestion,
  editedValue,
  disabled,
  onComplete,
}: Props) {
  const [status, setStatus] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  async function send(action: Action) {
    if (!ticketId) return
    setPending(true)
    setStatus(null)
    try {
      const body: any = { action, agent_id: 'agent-1' }
      if (action === 'edited') body.edited_response = editedValue
      if (action === 'escalated') body.escalation_confirmed = true
      const res = await fetch(`${API_BASE}/tickets/${ticketId}/feedback`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      })
      if (!res.ok) throw new Error(`HTTP ${res.status}`)
      setStatus(action)
      onComplete?.()
    } catch (err) {
      setStatus(`error`)
    } finally {
      setPending(false)
    }
  }

  const edited = editedValue.trim() !== suggestion.trim()

  if (status && status !== 'error') {
    const labels: Record<string, { text: string; style: string }> = {
      accepted: { text: 'Reply sent', style: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
      edited: { text: 'Edited reply sent', style: 'bg-emerald-50 text-emerald-700 border-emerald-200' },
      escalated: { text: 'Escalated to human', style: 'bg-amber-50 text-amber-700 border-amber-200' },
      rejected: { text: 'Reply rejected', style: 'bg-rose-50 text-rose-700 border-rose-200' },
    }
    const info = labels[status] ?? labels.accepted
    return (
      <div className={`mt-4 px-4 py-2.5 rounded-lg border text-sm font-medium ${info.style}`}>
        {info.text}
      </div>
    )
  }

  return (
    <div className="flex items-center gap-2 mt-4 pt-4 border-t border-slate-100">
      <button
        disabled={disabled || pending}
        onClick={() => send(edited ? 'edited' : 'accepted')}
        className="px-4 py-2 bg-emerald-600 text-white rounded-lg text-sm font-medium disabled:opacity-40 hover:bg-emerald-700 transition-colors shadow-sm"
      >
        {pending ? 'Sending...' : edited ? 'Edit & Send' : 'Send Reply'}
      </button>
      <button
        disabled={disabled || pending}
        onClick={() => send('escalated')}
        className="px-4 py-2 bg-amber-500 text-white rounded-lg text-sm font-medium disabled:opacity-40 hover:bg-amber-600 transition-colors"
      >
        Escalate
      </button>
      <button
        disabled={disabled || pending}
        onClick={() => send('rejected')}
        className="px-4 py-2 text-rose-600 hover:bg-rose-50 rounded-lg text-sm font-medium disabled:opacity-40 transition-colors border border-rose-200"
      >
        Reject
      </button>
      {status === 'error' && (
        <span className="text-xs text-rose-500 ml-2">Failed to submit feedback</span>
      )}
    </div>
  )
}
