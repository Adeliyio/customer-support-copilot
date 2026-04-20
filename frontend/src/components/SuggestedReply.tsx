type Props = {
  value: string
  onChange: (v: string) => void
  streaming: boolean
}

export default function SuggestedReply({ value, onChange, streaming }: Props) {
  return (
    <div className="relative">
      <textarea
        className={`w-full border rounded-lg p-4 text-sm leading-relaxed resize-none focus:outline-none focus:ring-2 focus:ring-blue-500 focus:border-transparent transition-colors ${
          streaming
            ? 'border-blue-300 bg-blue-50/30 min-h-[200px]'
            : 'border-slate-200 bg-white min-h-[200px]'
        }`}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder="The AI suggestion will appear here as it streams..."
        readOnly={streaming}
      />
      {streaming && value && (
        <div className="absolute bottom-3 right-3">
          <span className="inline-flex items-center gap-1 text-[11px] text-blue-500 bg-blue-50 px-2 py-0.5 rounded-full border border-blue-200">
            <span className="w-1.5 h-1.5 bg-blue-500 rounded-full animate-pulse" />
            generating
          </span>
        </div>
      )}
    </div>
  )
}
