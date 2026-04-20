export type Classification = {
  intents: string[]
  intent_scores: { label: string; confidence: number }[]
  urgency: 'low' | 'medium' | 'high' | 'critical'
  sentiment: number
  classifier_confidence: number
}

export type RetrievedChunk = {
  doc_id: string
  title: string
  text: string
  score: number
  source_type: 'knowledge_base' | 'past_ticket'
}

export type FinalPayload = {
  ticket_id: string
  classification: Classification | null
  retrieved_chunks: RetrievedChunk[]
  confidence_score: number
  decision: 'suggest' | 'escalate'
  escalation_reason: string | null
  explanation: string
  generated_response: string
  grounding_score: number
  guardrails_flags: string[]
}

export type QueueTicket = {
  id: string
  customer_id: string
  text: string
  status: string
  decision: string
  confidence_score: number
  escalation_reason: string | null
  created_at: string
}

export const API_BASE = '/api'
