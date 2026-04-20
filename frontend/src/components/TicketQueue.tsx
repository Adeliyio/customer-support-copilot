import { useEffect, useState } from 'react'
import { API_BASE, QueueTicket } from '../api'

type Props = {
  activeId: string | null
  onSelect: (ticket: QueueTicket) => void
  refreshKey: number
}

export default function TicketQueue({ activeId, onSelect, refreshKey }: Props) {
  const [filter, setFilter] = useState<string>('')
  const [tickets, setTickets] = useState<QueueTicket[]>([])

  useEffect(() => {
    const qs = filter ? `?status=${filter}` : ''
    fetch(`${API_BASE}/tickets/queue${qs}`)
      .then((r) => r.json())
      .then(setTickets)
      .catch(() => setTickets([]))
  }, [filter, refreshKey])

  const filters = [
    { value: '', label: 'All' },
    { value: 'suggested', label: 'Suggested' },
    { value: 'escalated', label: 'Escalated' },
    { value: 'resolved', label: 'Resolved' },
  ]

  return (
    <div className="flex flex-col h-full">
      <div className="p-4 pb-2">
        <h2 className="text-sm font-semibold text-slate-800 mb-3">Ticket Queue</h2>
        <div className="flex gap-1">
          {filters.map((f) => (
            <button
              key={f.value}
              onClick={() => setFilter(f.value)}
              className={`px-2.5 py-1 rounded-md text-xs font-medium transition-colors ${
                filter === f.value
                  ? 'bg-blue-600 text-white'
                  : 'bg-slate-100 text-slate-600 hover:bg-slate-200'
              }`}
            >
              {f.label}
            </button>
          ))}
        </div>
      </div>

      <div className="flex-1 overflow-y-auto custom-scroll border-t border-slate-100">
        {tickets.length === 0 && (
          <div className="p-8 text-center">
            <div className="text-slate-300 text-2xl mb-2">
              <svg className="w-8 h-8 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M20 13V6a2 2 0 00-2-2H6a2 2 0 00-2 2v7m16 0v5a2 2 0 01-2 2H6a2 2 0 01-2-2v-5m16 0h-2.586a1 1 0 00-.707.293l-2.414 2.414a1 1 0 01-.707.293h-3.172a1 1 0 01-.707-.293l-2.414-2.414A1 1 0 006.586 13H4" />
              </svg>
            </div>
            <div className="text-xs text-slate-400">No tickets yet</div>
            <div className="text-xs text-slate-300 mt-1">Process a ticket to see it here</div>
          </div>
        )}
        {tickets.map((t) => {
          const active = t.id === activeId
          return (
            <div
              key={t.id}
              onClick={() => onSelect(t)}
              className={`px-4 py-3 cursor-pointer border-b border-slate-50 transition-colors ${
                active
                  ? 'bg-blue-50 border-l-2 border-l-blue-500'
                  : 'hover:bg-slate-50 border-l-2 border-l-transparent'
              }`}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="font-mono text-[11px] text-slate-400">{t.id.slice(0, 8)}</span>
                <StatusPill status={t.status} />
              </div>
              <div className="text-xs text-slate-700 line-clamp-2 leading-relaxed">{t.text}</div>
              <div className="flex items-center justify-between mt-1.5">
                <DecisionTag decision={t.decision} />
                <span className="text-[10px] text-slate-400">
                  {Math.round((t.confidence_score || 0) * 100)}% conf
                </span>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

function StatusPill({ status }: { status: string }) {
  const styles: Record<string, string> = {
    pending: 'bg-slate-100 text-slate-600',
    suggested: 'bg-emerald-50 text-emerald-700',
    escalated: 'bg-rose-50 text-rose-700',
    resolved: 'bg-blue-50 text-blue-700',
  }
  return (
    <span className={`px-1.5 py-0.5 rounded text-[10px] font-medium ${styles[status] ?? styles.pending}`}>
      {status}
    </span>
  )
}

function DecisionTag({ decision }: { decision: string }) {
  if (decision === 'escalate') {
    return (
      <span className="text-[10px] text-rose-600 font-medium flex items-center gap-0.5">
        <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L3.34 16.5c-.77.833.192 2.5 1.732 2.5z" />
        </svg>
        escalate
      </span>
    )
  }
  return (
    <span className="text-[10px] text-emerald-600 font-medium flex items-center gap-0.5">
      <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
      </svg>
      suggest
    </span>
  )
}
