import { useEffect, useState } from 'react'
import { useTicketStream } from '../hooks/useTicketStream'
import TicketQueue from '../components/TicketQueue'
import SuggestedReply from '../components/SuggestedReply'
import ConfidenceIndicator from '../components/ConfidenceIndicator'
import EscalationBadge from '../components/EscalationBadge'
import ExplanationPanel from '../components/ExplanationPanel'
import FeedbackWidget from '../components/FeedbackWidget'
import type { QueueTicket, FinalPayload, RetrievedChunk } from '../api'
import { API_BASE } from '../api'

export default function Dashboard() {
  const [ticketText, setTicketText] = useState('')
  const [edited, setEdited] = useState('')
  const [activeTicket, setActiveTicket] = useState<QueueTicket | null>(null)
  const [refreshKey, setRefreshKey] = useState(0)
  const [loadedExplanation, setLoadedExplanation] = useState<any | null>(null)
  const stream = useTicketStream()

  useEffect(() => {
    if (stream.final?.generated_response) {
      setEdited(stream.final.generated_response)
    } else if (stream.tokens) {
      setEdited(stream.tokens)
    }
  }, [stream.tokens, stream.final])

  async function submit() {
    if (!ticketText.trim()) return
    setEdited('')
    setActiveTicket(null)
    setLoadedExplanation(null)
    await stream.start(ticketText)
    setRefreshKey((k) => k + 1)
  }

  async function chooseQueueTicket(t: QueueTicket) {
    setActiveTicket(t)
    setTicketText(t.text)
    setLoadedExplanation(null)
    // Load the full explanation data from the API
    try {
      const res = await fetch(`${API_BASE}/tickets/${t.id}/explanation`)
      if (res.ok) {
        const data = await res.json()
        setLoadedExplanation(data)
        setEdited(data.generated_response || '')
      }
    } catch {
      // Ignore — user can still process the ticket
    }
  }

  const cls = stream.classification ?? loadedExplanation?.classification ?? null
  const decision = stream.final?.decision ?? loadedExplanation?.decision ?? activeTicket?.decision ?? 'suggest'
  const confidence = stream.final?.confidence_score ?? loadedExplanation?.confidence_score ?? activeTicket?.confidence_score ?? 0
  const escalationReason =
    stream.final?.escalation_reason ?? loadedExplanation?.escalation_reason ?? activeTicket?.escalation_reason ?? null
  const chunks: RetrievedChunk[] =
    stream.retrieved.length
      ? stream.retrieved
      : stream.final?.retrieved_chunks ?? loadedExplanation?.retrieved_chunks ?? []
  const ticketId = stream.final?.ticket_id ?? activeTicket?.id ?? ''
  const guardFlags = stream.final?.guardrails_flags ?? stream.guardrails?.flags ?? loadedExplanation?.guardrails_flags ?? []
  const explanation = stream.final?.explanation ?? loadedExplanation?.explanation ?? null
  const groundingScore = stream.final?.grounding_score ?? loadedExplanation?.grounding_score ?? 0
  const generatedResponse = stream.final?.generated_response ?? loadedExplanation?.generated_response ?? ''
  const hasResult = !!(cls || stream.tokens || stream.final || loadedExplanation)

  return (
    <div className="flex h-[calc(100vh-52px)]">
      {/* Left sidebar — Ticket Queue */}
      <aside className="w-80 border-r border-slate-200 bg-white flex-shrink-0 flex flex-col">
        <TicketQueue
          activeId={ticketId || null}
          onSelect={chooseQueueTicket}
          refreshKey={refreshKey}
        />
      </aside>

      {/* Main area */}
      <main className="flex-1 overflow-y-auto custom-scroll">
        <div className="max-w-4xl mx-auto p-6 space-y-4">
          {/* Step 1: Ticket Input */}
          <section className="bg-white rounded-lg border border-slate-200 p-5 shadow-sm">
            <div className="flex items-center gap-2 mb-3">
              <div className="w-6 h-6 rounded-full bg-blue-100 text-blue-700 text-xs font-bold flex items-center justify-center">
                1
              </div>
              <h2 className="text-sm font-semibold text-slate-800">Customer Ticket</h2>
            </div>
            <textarea
              value={ticketText}
              onChange={(e) => setTicketText(e.target.value)}
              placeholder="Paste or type a customer's support ticket here..."
              className="w-full border border-slate-200 rounded-lg p-3 text-sm h-24 resize-none focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent bg-slate-50"
            />
            <div className="flex items-center gap-3 mt-3">
              <button
                onClick={submit}
                disabled={stream.inProgress || !ticketText.trim()}
                className="px-5 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium disabled:opacity-40 hover:bg-blue-700 transition-colors shadow-sm"
              >
                {stream.inProgress ? (
                  <span className="flex items-center gap-2">
                    <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                      <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                      <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                    </svg>
                    Processing...
                  </span>
                ) : (
                  'Process Ticket'
                )}
              </button>
              {stream.inProgress && (
                <button
                  onClick={stream.stop}
                  className="px-4 py-2 text-slate-600 hover:text-slate-800 text-sm"
                >
                  Cancel
                </button>
              )}
              {stream.error && (
                <span className="text-xs text-rose-600 bg-rose-50 px-2 py-1 rounded">
                  {stream.error}
                </span>
              )}
            </div>
          </section>

          {/* Step 2: AI Analysis */}
          {hasResult && (
            <section className="bg-white rounded-lg border border-slate-200 shadow-sm animate-fade-in">
              <div className="flex items-center gap-2 p-4 pb-0">
                <div className="w-6 h-6 rounded-full bg-violet-100 text-violet-700 text-xs font-bold flex items-center justify-center">
                  2
                </div>
                <h2 className="text-sm font-semibold text-slate-800">AI Analysis</h2>
                {stream.inProgress && !stream.final && (
                  <span className="text-xs text-blue-500 animate-pulse ml-2">analyzing...</span>
                )}
              </div>

              <div className="p-4 grid grid-cols-2 lg:grid-cols-4 gap-4">
                {/* Intents */}
                <div>
                  <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wide mb-1.5">
                    Intents
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {cls?.intents.map((i: string) => (
                      <span
                        key={i}
                        className="text-xs bg-blue-50 text-blue-700 border border-blue-200 rounded-md px-2 py-0.5 font-medium"
                      >
                        {i}
                      </span>
                    )) ?? <span className="text-xs text-slate-400">--</span>}
                  </div>
                </div>

                {/* Urgency */}
                <div>
                  <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wide mb-1.5">
                    Urgency
                  </div>
                  <UrgencyBadge v={cls?.urgency ?? 'medium'} />
                </div>

                {/* Sentiment */}
                <div>
                  <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wide mb-1.5">
                    Sentiment
                  </div>
                  <SentimentBar v={cls?.sentiment ?? 0} />
                </div>

                {/* Decision */}
                <div>
                  <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wide mb-1.5">
                    Decision
                  </div>
                  <EscalationBadge decision={decision} reason={escalationReason} />
                </div>
              </div>

              {/* Confidence + Guardrails bar */}
              <div className="px-4 pb-4 flex items-center gap-6">
                <div className="flex-1 max-w-xs">
                  <ConfidenceIndicator value={confidence} />
                </div>
                {guardFlags.length > 0 && (
                  <div className="flex items-center gap-1">
                    <span className="text-[11px] font-medium text-rose-600">Guardrails:</span>
                    {guardFlags.map((f: string) => (
                      <span
                        key={f}
                        className="text-[11px] bg-rose-50 text-rose-700 border border-rose-200 rounded px-1.5 py-0.5"
                      >
                        {f}
                      </span>
                    ))}
                  </div>
                )}
                {guardFlags.length === 0 && (stream.guardrails?.safe || loadedExplanation) && (
                  <span className="text-[11px] text-emerald-600 font-medium">
                    Guardrails: PASS
                  </span>
                )}
              </div>
            </section>
          )}

          {/* Step 3: Suggested Reply + Sources */}
          {hasResult && (
            <section className="bg-white rounded-lg border border-slate-200 p-5 shadow-sm animate-fade-in">
              <div className="flex items-center gap-2 mb-3">
                <div className="w-6 h-6 rounded-full bg-emerald-100 text-emerald-700 text-xs font-bold flex items-center justify-center">
                  3
                </div>
                <h2 className="text-sm font-semibold text-slate-800">Suggested Reply</h2>
                {stream.inProgress && !stream.final && (
                  <span className="flex items-center gap-1.5 text-xs text-blue-500 ml-2">
                    <span className="w-1.5 h-1.5 bg-blue-500 rounded-full animate-pulse" />
                    streaming...
                  </span>
                )}
              </div>

              <SuggestedReply
                value={edited}
                onChange={setEdited}
                streaming={stream.inProgress && !stream.final}
              />

              {/* Actions */}
              <FeedbackWidget
                ticketId={ticketId}
                suggestion={generatedResponse || stream.tokens}
                editedValue={edited}
                disabled={stream.inProgress || !ticketId}
                onComplete={() => setRefreshKey((k) => k + 1)}
              />

              {/* Why this answer — inline under the reply */}
              {chunks.length > 0 && (
                <div className="mt-4">
                  <ExplanationPanel
                    explanation={explanation}
                    chunks={chunks}
                    groundingScore={groundingScore}
                  />
                </div>
              )}
            </section>
          )}

          {/* Empty state */}
          {!hasResult && (
            <div className="text-center py-20 text-slate-400">
              <div className="text-4xl mb-3 opacity-30">
                <svg className="w-16 h-16 mx-auto" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M8.625 12a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0H8.25m4.125 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0H12m4.125 0a.375.375 0 11-.75 0 .375.375 0 01.75 0zm0 0h-.375M21 12c0 4.556-4.03 8.25-9 8.25a9.764 9.764 0 01-2.555-.337A5.972 5.972 0 015.41 20.97a5.969 5.969 0 01-.474-.065 4.48 4.48 0 00.978-2.025c.09-.457-.133-.901-.467-1.226C3.93 16.178 3 14.189 3 12c0-4.556 4.03-8.25 9-8.25s9 3.694 9 8.25z" />
                </svg>
              </div>
              <div className="text-sm font-medium text-slate-500">No ticket selected</div>
              <div className="text-xs text-slate-400 mt-1">
                Enter a customer ticket above or select one from the queue
              </div>
            </div>
          )}
        </div>
      </main>
    </div>
  )
}

function UrgencyBadge({ v }: { v: string }) {
  const styles: Record<string, string> = {
    low: 'bg-slate-100 text-slate-600 border-slate-200',
    medium: 'bg-amber-50 text-amber-700 border-amber-200',
    high: 'bg-orange-50 text-orange-700 border-orange-200',
    critical: 'bg-rose-600 text-white border-rose-600',
  }
  return (
    <span
      className={`inline-block px-2 py-0.5 rounded-md text-xs font-medium border ${
        styles[v] ?? styles.medium
      }`}
    >
      {v}
    </span>
  )
}

function SentimentBar({ v }: { v: number }) {
  const pct = Math.round(((v + 1) / 2) * 100)
  const label = v <= -0.5 ? 'Negative' : v >= 0.5 ? 'Positive' : 'Neutral'
  const color = v < -0.3 ? 'bg-rose-500' : v > 0.3 ? 'bg-emerald-500' : 'bg-amber-500'
  return (
    <div>
      <div className="flex items-center gap-2">
        <div className="flex-1 h-2 bg-slate-100 rounded-full overflow-hidden">
          <div className={`h-2 rounded-full ${color}`} style={{ width: `${pct}%` }} />
        </div>
        <span className="text-xs text-slate-500 w-12 text-right">{v.toFixed(1)}</span>
      </div>
      <div className="text-[10px] text-slate-400 mt-0.5">{label}</div>
    </div>
  )
}
