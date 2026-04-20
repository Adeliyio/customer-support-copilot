import { useState } from 'react'
import type { RetrievedChunk } from '../api'

type Props = {
  explanation?: string | null
  chunks: RetrievedChunk[]
  groundingScore?: number
}

export default function ExplanationPanel({ explanation, chunks, groundingScore }: Props) {
  const [open, setOpen] = useState(true)

  return (
    <div className="border border-slate-200 rounded-lg overflow-hidden bg-slate-50/50">
      <button
        className="w-full text-left px-4 py-3 flex items-center justify-between hover:bg-slate-100 transition-colors"
        onClick={() => setOpen((v) => !v)}
      >
        <div className="flex items-center gap-2">
          <svg className="w-4 h-4 text-slate-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <span className="text-sm font-semibold text-slate-700">Why this answer?</span>
          <span className="text-xs text-slate-400">
            {chunks.length} source{chunks.length !== 1 ? 's' : ''} retrieved
          </span>
          {groundingScore != null && groundingScore > 0 && (
            <span className="text-xs bg-blue-50 text-blue-600 border border-blue-200 rounded px-1.5 py-0.5">
              grounding: {(groundingScore * 100).toFixed(0)}%
            </span>
          )}
        </div>
        <svg
          className={`w-4 h-4 text-slate-400 transition-transform ${open ? 'rotate-180' : ''}`}
          fill="none"
          stroke="currentColor"
          viewBox="0 0 24 24"
        >
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 9l-7 7-7-7" />
        </svg>
      </button>

      {open && (
        <div className="px-4 pb-4 space-y-3 border-t border-slate-200">
          {explanation && (
            <pre className="whitespace-pre-wrap text-xs bg-white border border-slate-200 rounded-lg p-3 font-mono text-slate-600 leading-relaxed mt-3">
              {explanation}
            </pre>
          )}

          <div className="mt-2">
            <div className="text-xs font-semibold text-slate-500 uppercase tracking-wide mb-2">
              Retrieved Sources
            </div>
            <div className="space-y-2">
              {chunks.map((c, i) => (
                <div
                  key={c.doc_id + i}
                  className="border border-slate-200 rounded-lg p-3 bg-white"
                >
                  <div className="flex items-center justify-between mb-1.5">
                    <div className="flex items-center gap-2">
                      <span className="text-[11px] font-mono font-medium text-slate-500 bg-slate-100 rounded px-1.5 py-0.5">
                        {c.doc_id}
                      </span>
                      <span className="text-xs font-medium text-slate-700">{c.title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <RelevanceBar score={c.score} />
                      <span
                        className={`text-[10px] font-medium rounded px-1.5 py-0.5 ${
                          c.source_type === 'knowledge_base'
                            ? 'bg-violet-50 text-violet-600 border border-violet-200'
                            : 'bg-sky-50 text-sky-600 border border-sky-200'
                        }`}
                      >
                        {c.source_type === 'knowledge_base' ? 'KB' : 'Past ticket'}
                      </span>
                    </div>
                  </div>
                  <div className="text-xs text-slate-600 leading-relaxed whitespace-pre-wrap">
                    {c.text.slice(0, 500)}
                    {c.text.length > 500 ? '...' : ''}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function RelevanceBar({ score }: { score: number }) {
  const pct = Math.round(score * 100)
  const color = pct >= 80 ? 'bg-emerald-500' : pct >= 50 ? 'bg-amber-500' : 'bg-slate-300'
  return (
    <div className="flex items-center gap-1">
      <div className="w-12 h-1.5 bg-slate-200 rounded-full overflow-hidden">
        <div className={`h-1.5 rounded-full ${color}`} style={{ width: `${pct}%` }} />
      </div>
      <span className="text-[10px] text-slate-400 w-7 text-right">{pct}%</span>
    </div>
  )
}
