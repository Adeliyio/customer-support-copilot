import EvalDashboard from '../components/EvalDashboard'

export default function AdminPage() {
  return (
    <div className="max-w-7xl mx-auto p-6 space-y-4">
      <div>
        <h1 className="text-lg font-bold text-slate-800">Evaluation Dashboard</h1>
        <p className="text-xs text-slate-500 mt-1 leading-relaxed max-w-2xl">
          Five-layer evaluation harness: LLM-as-judge scores, RAGAS-style metrics
          (faithfulness, relevancy, precision, recall), golden dataset regression,
          agent feedback analytics, and escalation confusion matrix.
          All computed locally by Llama 3.2 1B.
        </p>
      </div>
      <EvalDashboard />
    </div>
  )
}
