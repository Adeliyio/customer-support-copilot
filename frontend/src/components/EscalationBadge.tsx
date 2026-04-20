export default function EscalationBadge({
  decision,
  reason,
}: {
  decision: 'suggest' | 'escalate' | string
  reason?: string | null
}) {
  if (decision !== 'escalate') {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-md bg-emerald-50 text-emerald-700 border border-emerald-200">
        <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
        </svg>
        Suggest reply
      </span>
    )
  }
  return (
    <div className="inline-flex flex-col">
      <span className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-medium rounded-md bg-rose-50 text-rose-700 border border-rose-200">
        <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-2.5L13.732 4c-.77-.833-1.964-.833-2.732 0L3.34 16.5c-.77.833.192 2.5 1.732 2.5z" />
        </svg>
        Escalate to human
      </span>
      {reason && (
        <span className="text-[10px] text-slate-500 mt-1 ml-0.5">{reason}</span>
      )}
    </div>
  )
}
