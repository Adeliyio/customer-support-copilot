import { useEffect, useState } from 'react'
import { API_BASE } from '../api'

export default function EvalDashboard() {
  const [scores, setScores] = useState<any[]>([])
  const [trends, setTrends] = useState<any[]>([])
  const [stats, setStats] = useState<any | null>(null)
  const [low, setLow] = useState<any[]>([])
  const [calib, setCalib] = useState<any[]>([])
  const [confusion, setConfusion] = useState<any | null>(null)
  const [goldenRunning, setGoldenRunning] = useState(false)
  const [goldenResult, setGoldenResult] = useState<any | null>(null)

  async function load() {
    const [a, b, c, d, e, f] = await Promise.all([
      fetch(`${API_BASE}/eval/scores?limit=20`).then((r) => r.json()).catch(() => []),
      fetch(`${API_BASE}/eval/scores/trends?days=14`).then((r) => r.json()).catch(() => []),
      fetch(`${API_BASE}/eval/feedback/stats`).then((r) => r.json()).catch(() => null),
      fetch(`${API_BASE}/eval/low-scoring`).then((r) => r.json()).catch(() => []),
      fetch(`${API_BASE}/eval/calibration`).then((r) => r.json()).catch(() => []),
      fetch(`${API_BASE}/eval/escalation-confusion`).then((r) => r.json()).catch(() => null),
    ])
    setScores(a)
    setTrends(b)
    setStats(c)
    setLow(d)
    setCalib(e)
    setConfusion(f)
  }

  useEffect(() => {
    load()
    const interval = setInterval(load, 10000)
    return () => clearInterval(interval)
  }, [])

  async function runGolden() {
    setGoldenRunning(true)
    setGoldenResult(null)
    try {
      const res = await fetch(`${API_BASE}/eval/golden-dataset/run?threshold=0.65`, {
        method: 'POST',
      })
      const summary = await res.json()
      setGoldenResult(summary)
      load()
    } catch {
      setGoldenResult({ error: true })
    } finally {
      setGoldenRunning(false)
    }
  }

  return (
    <div className="space-y-4">
      {/* Top summary row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          label="Tickets Evaluated"
          value={scores.length.toString()}
          sub="total scored"
          color="blue"
        />
        <MetricCard
          label="Avg Overall Score"
          value={scores.length ? fmtPct(scores.reduce((a: number, s: any) => a + s.overall, 0) / scores.length) : '--'}
          sub="judge weighted avg"
          color="emerald"
        />
        <MetricCard
          label="Avg Faithfulness"
          value={scores.length ? fmtPct(scores.reduce((a: number, s: any) => a + s.faithfulness, 0) / scores.length) : '--'}
          sub="RAGAS metric"
          color="violet"
        />
        <MetricCard
          label="Feedback Actions"
          value={(stats?.total ?? 0).toString()}
          sub={stats?.total > 0 ? `${fmtPct(stats.acceptance_rate)} accepted` : 'no feedback yet'}
          color="amber"
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        {/* Score Trends Chart */}
        <Card title="Score Trends (14-day)" subtitle="Daily average across all evaluated tickets">
          {trends.length === 0 ? (
            <EmptyState msg="Process tickets to see score trends over time" />
          ) : (
            <div>
              <BarChart data={trends} />
              <table className="w-full text-xs mt-3">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-100">
                    <th className="text-left py-1.5 font-medium">Date</th>
                    <th className="text-center py-1.5 font-medium">N</th>
                    <th className="text-center py-1.5 font-medium">Overall</th>
                    <th className="text-center py-1.5 font-medium">Grounding</th>
                    <th className="text-center py-1.5 font-medium">Faithful</th>
                    <th className="text-center py-1.5 font-medium">Relevancy</th>
                  </tr>
                </thead>
                <tbody>
                  {trends.map((t: any) => (
                    <tr key={t.date} className="border-b border-slate-50 hover:bg-slate-50">
                      <td className="py-1.5 font-mono">{t.date}</td>
                      <td className="text-center">{t.n}</td>
                      <td className="text-center">
                        <ScorePill v={t.overall} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={t.grounding} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={t.faithfulness} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={t.answer_relevancy} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        {/* Recent Judge Scores */}
        <Card title="Recent Judge Scores" subtitle="Per-ticket 4-dimension LLM-as-judge results">
          {scores.length === 0 ? (
            <EmptyState msg="No tickets have been scored yet" />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="text-slate-400 border-b border-slate-100">
                    <th className="text-left py-1.5 font-medium">Ticket</th>
                    <th className="text-center py-1.5 font-medium">Overall</th>
                    <th className="text-center py-1.5 font-medium">Ground</th>
                    <th className="text-center py-1.5 font-medium">Complete</th>
                    <th className="text-center py-1.5 font-medium">Tone</th>
                    <th className="text-center py-1.5 font-medium">Cohere</th>
                    <th className="text-center py-1.5 font-medium">Faith</th>
                    <th className="text-center py-1.5 font-medium">Conf</th>
                  </tr>
                </thead>
                <tbody>
                  {scores.map((s: any) => (
                    <tr
                      key={s.ticket_id + s.timestamp}
                      className="border-b border-slate-50 hover:bg-slate-50"
                    >
                      <td className="py-1.5 font-mono text-slate-500">{s.ticket_id.slice(0, 8)}</td>
                      <td className="text-center">
                        <ScorePill v={s.overall} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={s.grounding} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={s.completeness} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={s.tone} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={s.coherence} />
                      </td>
                      <td className="text-center">
                        <ScorePill v={s.faithfulness} />
                      </td>
                      <td className="text-center text-slate-400">{fmtPct(s.confidence)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        {/* Feedback Summary */}
        <Card title="Agent Feedback Analytics" subtitle="Acceptance, edit, rejection, escalation rates">
          {!stats || stats.total === 0 ? (
            <EmptyState msg="Use Send/Escalate/Reject buttons on the Dashboard to generate feedback data" />
          ) : (
            <div className="space-y-3">
              <div className="grid grid-cols-2 gap-3">
                <FeedbackStat label="Acceptance rate" value={stats.acceptance_rate} color="emerald" />
                <FeedbackStat label="Edit rate" value={stats.edit_rate} color="amber" />
                <FeedbackStat label="Rejection rate" value={stats.rejection_rate} color="rose" />
                <FeedbackStat label="Escalation override" value={stats.escalation_override_rate} color="violet" />
              </div>
              <div className="flex items-center justify-between text-xs bg-slate-50 rounded-lg p-3">
                <span className="text-slate-500">Total feedback actions</span>
                <span className="font-semibold text-slate-700">{stats.total}</span>
              </div>
              {stats.avg_edit_distance > 0 && (
                <div className="flex items-center justify-between text-xs bg-slate-50 rounded-lg p-3">
                  <span className="text-slate-500">Avg edit distance</span>
                  <span className="font-semibold text-slate-700">
                    {stats.avg_edit_distance.toFixed(1)} chars
                  </span>
                </div>
              )}
            </div>
          )}
        </Card>

        {/* Escalation Confusion Matrix */}
        <Card
          title="Escalation Confusion Matrix"
          subtitle="System escalation vs. agent override accuracy"
        >
          {!confusion || (confusion.tp + confusion.fp + confusion.fn + confusion.tn === 0) ? (
            <EmptyState msg="Submit feedback (Send Reply / Escalate) on processed tickets to populate the confusion matrix" />
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-[auto_1fr_1fr] gap-1 text-xs">
                <div />
                <div className="text-center font-semibold text-slate-500 pb-1">
                  Agent escalated
                </div>
                <div className="text-center font-semibold text-slate-500 pb-1">
                  Agent sent reply
                </div>
                <div className="font-semibold text-slate-500 pr-2 flex items-center">
                  System escalated
                </div>
                <ConfCell value={confusion.tp} label="TP" color="emerald" />
                <ConfCell value={confusion.fp} label="FP" color="rose" />
                <div className="font-semibold text-slate-500 pr-2 flex items-center">
                  System suggested
                </div>
                <ConfCell value={confusion.fn} label="FN" color="amber" />
                <ConfCell value={confusion.tn} label="TN" color="emerald" />
              </div>
              <div className="grid grid-cols-3 gap-3">
                <ConfMetric label="Precision" v={confusion.precision} target={0.85} />
                <ConfMetric label="Recall" v={confusion.recall} target={0.8} />
                <ConfMetric label="Accuracy" v={confusion.accuracy} target={0.85} />
              </div>
            </div>
          )}
        </Card>

        {/* Low-scoring tickets */}
        <Card
          title="Low-Scoring Tickets"
          subtitle="Candidates for golden dataset expansion"
        >
          {low.length === 0 ? (
            <EmptyState msg="No tickets scoring below the threshold. This is good!" positive />
          ) : (
            <div className="space-y-2 max-h-64 overflow-y-auto custom-scroll">
              {low.map((t: any) => (
                <div
                  key={t.ticket_id}
                  className="border border-slate-200 rounded-lg p-3 bg-slate-50/50"
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="font-mono text-[11px] text-slate-400">
                      {t.ticket_id.slice(0, 8)}
                    </span>
                    <ScorePill v={t.overall_score} />
                  </div>
                  <div className="text-xs text-slate-600 line-clamp-2">{t.text}</div>
                </div>
              ))}
            </div>
          )}
        </Card>

        {/* Calibration scatter */}
        <Card
          title="Confidence vs. Judge Score"
          subtitle="Calibration: do high-confidence responses actually score well?"
        >
          {calib.length < 2 ? (
            <EmptyState msg="Need more scored tickets for calibration analysis" />
          ) : (
            <ScatterPlot points={calib.map((p: any) => ({ x: p.confidence, y: p.overall }))} />
          )}
        </Card>
      </div>

      {/* Golden Dataset — full width */}
      <Card
        title="Golden Dataset Regression"
        subtitle="Run the curated 100-entry test suite to check for regressions after prompt or model changes"
      >
        <div className="flex items-center gap-4">
          <button
            onClick={runGolden}
            disabled={goldenRunning}
            className="px-4 py-2 bg-blue-600 text-white rounded-lg text-sm font-medium disabled:opacity-40 hover:bg-blue-700 transition-colors shadow-sm flex items-center gap-2"
          >
            {goldenRunning ? (
              <>
                <svg className="animate-spin h-4 w-4" viewBox="0 0 24 24">
                  <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" fill="none" />
                  <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v4a4 4 0 00-4 4H4z" />
                </svg>
                Running regression suite...
              </>
            ) : (
              'Run golden dataset'
            )}
          </button>
          <p className="text-xs text-slate-400">
            Processes all 100 entries through the pipeline and scores each against the expected output.
            Takes several minutes on CPU.
          </p>
        </div>
        {goldenResult && !goldenResult.error && (
          <div className="mt-4 border border-slate-200 rounded-lg p-4 bg-slate-50 animate-fade-in">
            <div className="flex items-center gap-4 mb-3">
              <div className="text-2xl font-bold text-slate-800">
                {(goldenResult.pass_rate * 100).toFixed(1)}%
              </div>
              <div className="text-sm text-slate-500">pass rate</div>
              {goldenResult.regressions?.length > 0 && (
                <span className="text-xs bg-rose-50 text-rose-700 border border-rose-200 rounded-lg px-2 py-0.5">
                  {goldenResult.regressions.length} regression(s)
                </span>
              )}
            </div>
            {goldenResult.category_results && (
              <div className="grid grid-cols-2 lg:grid-cols-4 gap-2">
                {Object.entries(goldenResult.category_results).map(([cat, rate]: [string, any]) => (
                  <div key={cat} className="bg-white border rounded-lg p-2 text-center">
                    <div className="text-[11px] text-slate-400 capitalize">{cat.replace(/_/g, ' ')}</div>
                    <div className="font-semibold text-sm">{(rate * 100).toFixed(0)}%</div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
        {goldenResult?.error && (
          <div className="mt-3 text-xs text-rose-600 bg-rose-50 border border-rose-200 rounded-lg p-3">
            Golden dataset run failed. Ensure Ollama is running and the model is available.
          </div>
        )}
      </Card>
    </div>
  )
}

// ----- Helper components -----

function fmtPct(v: number | undefined | null): string {
  if (v == null) return '--'
  return (v * 100).toFixed(0) + '%'
}

function Card({
  title,
  subtitle,
  children,
}: {
  title: string
  subtitle?: string
  children: React.ReactNode
}) {
  return (
    <div className="bg-white rounded-lg border border-slate-200 p-4 shadow-sm">
      <div className="mb-3">
        <div className="text-sm font-semibold text-slate-800">{title}</div>
        {subtitle && <div className="text-[11px] text-slate-400 mt-0.5">{subtitle}</div>}
      </div>
      {children}
    </div>
  )
}

function MetricCard({
  label,
  value,
  sub,
  color,
}: {
  label: string
  value: string
  sub: string
  color: string
}) {
  const accents: Record<string, string> = {
    blue: 'border-t-blue-500',
    emerald: 'border-t-emerald-500',
    violet: 'border-t-violet-500',
    amber: 'border-t-amber-500',
  }
  return (
    <div
      className={`bg-white rounded-lg border border-slate-200 border-t-2 ${accents[color]} p-4 shadow-sm`}
    >
      <div className="text-[11px] font-medium text-slate-400 uppercase tracking-wide">{label}</div>
      <div className="text-2xl font-bold text-slate-800 mt-1">{value}</div>
      <div className="text-[11px] text-slate-400 mt-0.5">{sub}</div>
    </div>
  )
}

function EmptyState({ msg, positive }: { msg: string; positive?: boolean }) {
  return (
    <div className="py-8 text-center">
      <div className={`text-xs ${positive ? 'text-emerald-500' : 'text-slate-400'}`}>{msg}</div>
    </div>
  )
}

function ScorePill({ v }: { v: number | undefined | null }) {
  if (v == null) return <span className="text-slate-300">--</span>
  const pct = Math.round(v * 100)
  const bg =
    pct >= 75
      ? 'bg-emerald-50 text-emerald-700'
      : pct >= 55
        ? 'bg-amber-50 text-amber-700'
        : 'bg-rose-50 text-rose-700'
  return <span className={`inline-block px-1.5 py-0.5 rounded text-[11px] font-medium ${bg}`}>{pct}%</span>
}

function FeedbackStat({
  label,
  value,
  color,
}: {
  label: string
  value: number
  color: string
}) {
  const pct = Math.round(value * 100)
  const barColors: Record<string, string> = {
    emerald: 'bg-emerald-500',
    amber: 'bg-amber-500',
    rose: 'bg-rose-500',
    violet: 'bg-violet-500',
  }
  return (
    <div className="bg-slate-50 rounded-lg p-3">
      <div className="flex items-center justify-between mb-1.5">
        <span className="text-[11px] text-slate-500">{label}</span>
        <span className="text-xs font-semibold text-slate-700">{pct}%</span>
      </div>
      <div className="w-full h-1.5 bg-slate-200 rounded-full overflow-hidden">
        <div
          className={`h-1.5 rounded-full ${barColors[color] ?? 'bg-slate-400'}`}
          style={{ width: `${Math.max(pct, 2)}%` }}
        />
      </div>
    </div>
  )
}

function ConfCell({ value, label, color }: { value: number; label: string; color: string }) {
  const bgs: Record<string, string> = {
    emerald: 'bg-emerald-50 border-emerald-200',
    rose: 'bg-rose-50 border-rose-200',
    amber: 'bg-amber-50 border-amber-200',
  }
  return (
    <div className={`border rounded-lg p-3 text-center ${bgs[color]}`}>
      <div className="text-[10px] text-slate-500">{label}</div>
      <div className="text-lg font-bold text-slate-700">{value}</div>
    </div>
  )
}

function ConfMetric({ label, v, target }: { label: string; v: number; target: number }) {
  const pct = Math.round(v * 100)
  const hit = v >= target
  return (
    <div className="text-center bg-slate-50 rounded-lg p-2">
      <div className="text-[10px] text-slate-400">{label}</div>
      <div className={`text-lg font-bold ${hit ? 'text-emerald-600' : 'text-amber-600'}`}>
        {pct}%
      </div>
      <div className="text-[10px] text-slate-400">target: {Math.round(target * 100)}%</div>
    </div>
  )
}

function BarChart({ data }: { data: any[] }) {
  const maxN = Math.max(...data.map((d) => d.n), 1)
  return (
    <div className="flex items-end gap-1 h-20 mb-2">
      {data.map((d: any) => {
        const pct = Math.round(d.overall * 100)
        const color = pct >= 75 ? 'bg-emerald-500' : pct >= 55 ? 'bg-amber-500' : 'bg-rose-500'
        return (
          <div key={d.date} className="flex-1 flex flex-col items-center gap-0.5 group relative">
            <div className="text-[10px] text-slate-400 font-medium">{pct}%</div>
            <div
              className={`w-full rounded-t ${color} transition-all`}
              style={{ height: `${Math.max((d.overall / 1) * 100, 4)}%` }}
            />
            <div className="text-[9px] text-slate-400 mt-0.5">
              {d.date.slice(5)}
            </div>
          </div>
        )
      })}
    </div>
  )
}

function ScatterPlot({ points }: { points: { x: number; y: number }[] }) {
  const w = 280
  const h = 200
  const pad = 30
  return (
    <div className="flex justify-center">
      <svg width={w} height={h}>
        {/* Grid */}
        {[0, 0.25, 0.5, 0.75, 1].map((v) => (
          <g key={v}>
            <line
              x1={pad}
              y1={h - pad - v * (h - 2 * pad)}
              x2={w - pad}
              y2={h - pad - v * (h - 2 * pad)}
              stroke="#e2e8f0"
              strokeWidth={0.5}
            />
            <text
              x={pad - 4}
              y={h - pad - v * (h - 2 * pad) + 3}
              textAnchor="end"
              className="text-[9px] fill-slate-400"
            >
              {Math.round(v * 100)}
            </text>
          </g>
        ))}
        {/* Diagonal guide */}
        <line
          x1={pad}
          y1={h - pad}
          x2={w - pad}
          y2={pad}
          stroke="#cbd5e1"
          strokeDasharray="4 2"
          strokeWidth={0.5}
        />
        {/* Axis labels */}
        <text x={w / 2} y={h - 4} textAnchor="middle" className="text-[10px] fill-slate-400">
          Confidence
        </text>
        <text
          x={8}
          y={h / 2}
          textAnchor="middle"
          className="text-[10px] fill-slate-400"
          transform={`rotate(-90 8 ${h / 2})`}
        >
          Judge Score
        </text>
        {/* Points */}
        {points.map((p, i) => (
          <circle
            key={i}
            cx={pad + p.x * (w - 2 * pad)}
            cy={h - pad - p.y * (h - 2 * pad)}
            r={4}
            fill="#3b82f6"
            opacity={0.7}
            stroke="#fff"
            strokeWidth={1}
          />
        ))}
      </svg>
    </div>
  )
}
