export default function ConfidenceIndicator({ value }: { value: number }) {
  const pct = Math.round(value * 100)
  const color =
    pct >= 75 ? 'bg-emerald-500' : pct >= 55 ? 'bg-amber-500' : 'bg-rose-500'
  const label =
    pct >= 75 ? 'text-emerald-700' : pct >= 55 ? 'text-amber-700' : 'text-rose-700'
  return (
    <div className="w-full">
      <div className="flex items-center justify-between text-[11px] mb-1">
        <span className="text-slate-400 font-medium uppercase tracking-wide">Confidence</span>
        <span className={`font-bold ${label}`}>{pct}%</span>
      </div>
      <div className="w-full h-2 bg-slate-100 rounded-full overflow-hidden">
        <div
          className={`h-2 rounded-full ${color} transition-all duration-500`}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  )
}
