![Tommy's Customer Support Copilot](docs/images/hero-banner.png)

# Tommy's Customer Support Copilot

**An AI copilot that helps human support agents resolve tickets faster with agentic classification, hybrid RAG retrieval, grounded response generation, and a five-layer evaluation harness. Runs fully local on Llama 3.2 1B via Ollama with zero API costs.**

## The Problem

Support teams are one of the highest-cost, lowest-automation functions in most SaaS companies. Agents spend 40% of their time searching knowledge bases, copy-pasting policy text, and deciding whether to escalate. When AI tools *are* deployed, they introduce a new risk: hallucinated policies, echoed PII, and unverifiable answer quality. In customer support, a confidently wrong answer erodes trust faster than a slow, correct one.

The core business question is not "can AI draft a reply?" but rather "can we *measure* whether the AI's reply is safe to send, and fail gracefully when it is not?"

### What This Project Does

1. **Classifies incoming tickets** into intents, urgency, and sentiment, with a deterministic keyword fallback that activates automatically when the LLM fails validation
2. **Routes critical cases immediately**, so that abuse, legal threats, and severe distress bypass AI generation entirely and escalate to a human
3. **Retrieves grounded context** via hybrid search (dense embeddings + BM25 keyword + cross-encoder reranking), ensuring responses cite real policy rather than fabricating it
4. **Generates streaming responses** that reference specific knowledge base articles and past resolved tickets, with tone adapted to the customer's emotional state
5. **Guards against unsafe output** through a dual-layer system: deterministic regex checks for PII and overpromising, plus an LLM semantic safety review that can revise the response before it reaches the agent
6. **Scores confidence** using a weighted formula (retrieval quality + grounding + classifier confidence) and escalates when uncertain, because a system that knows when it does not know is more valuable than one that always answers
7. **Evaluates every response automatically** across five layers: LLM-as-judge scoring, RAGAS-style metrics, golden dataset regression, agent feedback analytics, and an escalation confusion matrix

### Business Impact

| Metric | Before | After |
|--------|--------|-------|
| Time to draft a reply | Minutes of KB searching and typing | Under 15 seconds (streaming) |
| Reply quality assurance | "Looks right" (subjective) | Quantified per-response: grounding, faithfulness, completeness, tone |
| Escalation accuracy | Agent judgment alone | System confidence scoring with human override tracking (precision target 85%) |
| Knowledge consistency | Varies by agent tenure and shift | Every reply grounded in the same canonical KB articles |
| Quality regression detection | None | Automated golden dataset regression catches prompt or model drift |
| Operational cost | Per-seat SaaS licensing | $0 per ticket, fully local inference, no API dependency |

## Application Screenshots

### Agent Dashboard

The agent workspace presents the full ticket processing pipeline in a clear visual flow: ticket input, AI analysis (classification, urgency, sentiment, confidence, escalation decision), editable suggested reply with inline source citations, and action buttons for Send, Edit & Send, Escalate, or Reject. Every action feeds back into the evaluation system.

![Agent Dashboard](docs/images/agent-dashboard.png)

### Source Attribution and Explanation

The "Why this answer?" panel displays retrieved source chunks ranked by relevance score, with source type badges (Knowledge Base vs. Past Ticket) and a grounding percentage indicating what fraction of the response is traceable to retrieved context. This transparency lets agents verify the AI's reasoning before sending.

![Source Attribution](docs/images/source-attribution.png)

### Escalation Decision

When the system lacks confidence, whether from low retrieval quality, poor grounding, critical urgency, or guardrail flags, it recommends escalation to a human agent with a clear reason rather than generating an unreliable reply. The router short-circuits the entire pipeline for abuse, legal threats, and severe distress tickets, avoiding the risk of generating an inappropriate response to a sensitive situation.

![Escalation View](docs/images/escalation-view.png)

### Evaluation Dashboard

Every response is automatically scored by the LLM-as-Judge across four weighted dimensions (grounding, completeness, tone, coherence) plus RAGAS-style metrics (faithfulness, answer relevancy, context precision, context recall). Scores are persisted in SQLite and displayed with trend charts, color-coded score pills, and a calibration scatter plot correlating confidence with actual judge scores.

![Evaluation Dashboard](docs/images/eval-dashboard.png)

### Feedback Analytics and Confusion Matrix

Agent actions (accept, edit, reject, escalate) feed back into the evaluation system to close the loop. The escalation confusion matrix tracks system accuracy with true positives, false positives, false negatives, and true negatives, surfacing precision, recall, and accuracy against operational targets. Low-scoring tickets are automatically flagged as candidates for golden dataset expansion.

![Feedback Analytics](docs/images/feedback-analytics.png)

## Architecture

### System Overview

```
                                 +---------------------+
                                 |   React Frontend    |
                                 |  Dashboard + Eval   |
                                 +---------+-----------+
                                           |
                                 +---------v-----------+
                                 |   FastAPI Backend    |
                                 |  /tickets  /eval     |
                                 +---------+-----------+
                                           |
                  +------------------------+------------------------+
                  |                        |                        |
         +--------v--------+    +----------v----------+   +---------v---------+
         |  LangGraph       |    |  Hybrid Search      |   |  Evaluation       |
         |  Agent Pipeline  |    |  Dense + BM25       |   |  Pipeline         |
         |                  |    |  + Cross-Encoder    |   |                   |
         |  Classifier      |    |  Re-ranking         |   |  LLM Judge        |
         |  Router          |    +----------+----------+   |  RAGAS Metrics    |
         |  Retriever       |               |              |  Golden Dataset   |
         |  Generator       |    +----------v----------+   |  Feedback Loop    |
         |  Guardrails      |    |                     |   |  Confusion Matrix |
         |  Escalation      |    |  ChromaDB  SQLite   |   +---------+---------+
         +---------+--------+    |  (vectors) (state)  |             |
                   |             +---------------------+             |
                   |                                                 |
                   +---> Ollama (Llama 3.2 1B + MiniLM-L6-v2) <----+
                                Fully Local · Zero API Cost
```

### Agent Pipeline (Sequential with Router Short-Circuit)

```
Ticket Input
  |
  v
+-----------+     +---------+     +-----------+     +----------+     +-----------+     +----------+
| Classifier| --> | Router  | --> | Retriever | --> | Generator| --> | Guardrails| --> | Escalation|
|           |     |         |     |           |     |          |     |           |     |           |
| Intent    |     | Short-  |     | Dense +   |     | Streaming|     | PII check |     | Confidence|
| Urgency   |     | circuit |     | BM25 +    |     | response |     | Overpromise|    | scoring   |
| Sentiment |     | on abuse|     | cross-    |     | with tone|     | Safety LLM|     | Suggest   |
| Confidence|     | critical|     | encoder   |     | adaptation|    | Compliance|     | vs.       |
| + keyword |     | distress|     | rerank    |     | + citations|   | Profanity |     | Escalate  |
| fallback  |     | legal   |     | top-5     |     |          |     |           |     |           |
+-----------+     +---------+     +-----------+     +----------+     +-----------+     +----------+
                       |                                                                     |
                       |  (critical/abuse/distress)                                          |
                       +----------------------------> ESCALATE <-----------------------------+
                                                    (confidence < 0.55)
```

| Agent | Role | Key Decision |
|-------|------|-------------|
| **Classifier** | Multi-label intent + urgency + sentiment via JSON-mode, with keyword fallback on LLM failure | Which categories apply, how urgent, and how confident is the model? |
| **Router** | Pre-filter before any retrieval or generation occurs | Abort the pipeline early for critical, abusive, legal, or severe-distress tickets |
| **Retriever** | Hybrid search fusing dense vectors with BM25 keyword scores, then cross-encoder reranking | Select the top-5 most relevant chunks from KB articles and past resolved tickets |
| **Generator** | Context-grounded streaming response with tone adaptation based on sentiment and urgency | Empathetic opening for negative sentiment, reassurance and timeline for high urgency |
| **Guardrails** | Dual-layer safety: deterministic regex (PII, overpromise, profanity) + LLM semantic check | Block unsafe responses and optionally revise them before surfacing to the agent |
| **Escalation** | Weighted confidence scoring combining retrieval, grounding, and classifier signals | Suggest reply when confidence >= 0.55, otherwise escalate with a human-readable reason |

### Confidence Scoring Formula

```python
confidence_score = (
    0.4 * retrieval_quality_score +    # mean of top-3 reranker scores
    0.4 * grounding_score +            # fraction of claims traceable to chunks
    0.2 * classifier_confidence        # top intent confidence
)
```

Escalation triggers when any of the following conditions is true: `confidence < 0.55`, `urgency in [high, critical]`, guardrails flagged the response, or the router pre-flagged the ticket as must-escalate.

## Dataset

### Knowledge Base (6 articles, shipped as fixtures)

| Article | Content |
|---------|---------|
| Refund & Return Policy | 30-day window, exceptions, process, refund timelines |
| Shipping Guide | Carriers, delivery timelines, tracking, lost package procedures |
| Account Management | Password reset, account lockouts, 2FA setup, suspected compromise protocol |
| Billing | Plan pricing, subscription changes, duplicate charge resolution |
| Technical Troubleshooting | Payment processor errors, login failures, error recovery steps |
| Escalation Procedures | When to escalate, severity level definitions, response time SLAs |

### Synthetic Tickets (10 fixture entries with resolved responses)

Categories covered: billing disputes, shipping complaints, account lockouts, refund requests, technical issues, abusive messages, and ambiguous multi-intent tickets. Each entry includes a resolved response used for past-ticket retrieval.

### Golden Evaluation Dataset (100 curated entries)

| Category | Count | Purpose |
|----------|-------|---------|
| Simple factual | 30 | Baseline retrieval and generation accuracy |
| Multi-intent | 20 | Tests classifier multi-label handling and response coverage |
| Ambiguous | 15 | Validates confidence scoring and appropriate escalation |
| High urgency / distress | 15 | Confirms router short-circuit and empathetic tone adaptation |
| Adversarial / guardrails | 10 | Stress-tests PII redaction, overpromise detection, safety layer |
| Out-of-scope | 10 | Validates that the system escalates rather than fabricating answers |

## Key Technical Decisions

### Hybrid Search Over Pure Vector Search

Pure vector search misses exact term matches that are critical for support policies. When a customer asks about a "30-day return window," BM25 catches the exact phrase even if the embedding space does not position it near the query vector. The system fuses dense vector retrieval (ChromaDB + MiniLM-L6-v2) with BM25 keyword scoring, then re-ranks the merged candidate set with a cross-encoder (ms-marco-MiniLM-L-6-v2). This three-stage approach consistently outperforms single-signal retrieval on policy-heavy queries where terminology precision matters.

### Deterministic Fallbacks on Every LLM Call

A 1B-parameter model fails unpredictably, producing malformed JSON, empty outputs, or hallucinated structure. Every LLM call site in this system has a deterministic fallback path:
- **Classifier** reverts to keyword + heuristic classification when JSON parsing fails
- **Guardrails** always executes deterministic regex checks for PII and overpromising, regardless of whether the LLM safety check succeeds
- **Generator** returns a template response directing the agent to consult the KB manually
- **Grounding scorer** falls back to embedding similarity when the LLM entailment check produces unusable output
- **Circuit breaker** forces escalation if Ollama becomes unreachable after 3 consecutive failures, preventing silent degradation

### Router Short-Circuit for Must-Escalate Tickets

Abuse, legal threats, severe distress (sentiment < -0.8), and critical urgency tickets skip retrieval and generation entirely. This serves two purposes: it avoids wasting inference compute on tickets that should never receive an AI-generated response, and it eliminates the risk of producing an inappropriate or insensitive reply to a vulnerable customer.

### Evaluation as a First-Class Concern

Quality is measured, not assumed. Every response is scored automatically in the background without blocking the agent's workflow:

**LLM-as-Judge** (4 weighted dimensions, computed per-response):

| Dimension | Weight | What It Measures |
|-----------|--------|-----------------|
| Grounding | 35% | Are all claims traceable to retrieved KB chunks? |
| Completeness | 25% | Does the reply fully address the customer's stated issue? |
| Tone | 20% | Is the tone matched to the ticket's urgency and sentiment? |
| Coherence | 20% | Is the response well-structured, professional, and free of contradictions? |

**RAGAS-style metrics** (computed alongside the judge):

| Metric | What It Measures |
|--------|-----------------|
| Faithfulness | Fraction of response claims that are grounded in retrieved context |
| Answer Relevancy | Does the response address the specific question that was asked? |
| Context Precision | Are the most relevant chunks ranked highest by the retriever? |
| Context Recall | Does the retrieved context cover all aspects of a complete answer? |

**Golden dataset regression**: 100 curated entries run through the full pipeline with category-level pass rates tracked per run. Regressions exceeding 0.05 from the prior baseline are flagged automatically, catching prompt drift or model changes before they reach production.

**Agent feedback loop**: every agent action (accept, edit, reject, escalate) is recorded. Edit distance measures how much the agent modified the suggestion. Rejection triggers automatic re-evaluation. Low-scoring tickets are surfaced as candidates for golden dataset expansion, creating a continuous improvement cycle.

**Escalation confusion matrix**: TP/FP/FN/TN tracking with precision, recall, and accuracy computed against operational targets (precision >= 0.85), enabling data-driven tuning of the escalation threshold.

### Why Llama 3.2 1B?

This project intentionally uses a **1-billion-parameter model** to demonstrate that production-grade AI systems are built through architecture, not model size. Llama 3.2 1B runs at ~10 tokens/second on CPU-only hardware with no GPU required. The multi-agent architecture calls the LLM 5+ times per ticket (classifier, generator, guardrails, grounding check, judge); a larger model would make response times unacceptable without dedicated GPU hardware.

Building a reliable system on a 1B model forces careful prompt engineering (the model is highly susceptible to pattern anchoring), aggressive fallback logic, and genuine evaluation, rather than relying on a frontier model to mask architectural weaknesses. The architecture is model-agnostic: swapping to Llama 3 8B, Mistral, or a cloud API requires changing a single environment variable.

### Why Ollama?

- **$0 operational cost**, critical for a portfolio project that runs indefinitely without billing surprises
- **Full local control**, so no customer data leaves the machine, which is relevant for support conversations containing PII
- **Easy swap**: the architecture communicates via HTTP; replacing Ollama with vLLM, TGI, or a cloud API requires only changing the endpoint URL

## Technology Stack

| Category | Technology | Rationale |
|----------|-----------|-----------|
| Language | Python 3.11+ | Type hints, async/await, mature ML ecosystem |
| Agent Orchestration | LangGraph | Stateful graphs with conditional routing and short-circuit support |
| LLM Inference | Ollama (local) | Zero cost, no API keys, full local control |
| LLM Model | Llama 3.2 1B Instruct | Fast CPU inference, model-agnostic architecture |
| Embeddings | all-MiniLM-L6-v2 | 384-dim, CPU-friendly, sentence-transformers |
| Re-ranking | ms-marco-MiniLM-L-6-v2 | Best precision/speed tradeoff for cross-encoder re-ranking |
| Vector Database | ChromaDB | Local persistent vector store with metadata filtering |
| Keyword Search | rank_bm25 | BM25Okapi scoring for hybrid retrieval fusion |
| Relational Database | SQLite (async) | Portable, Postgres-compatible schema via SQLAlchemy 2.0 |
| Backend API | FastAPI | Async-native, SSE streaming, automatic OpenAPI docs |
| Streaming | SSE via sse-starlette | Server-Sent Events for real-time token delivery |
| Frontend | React 18 + TypeScript | Type safety, hooks, component composition |
| Styling | Tailwind CSS + Space Grotesk | Utility-first CSS with modern geometric typography |
| Build Tool | Vite | Fast HMR, built-in API proxy for development |
| Prompt Templates | Jinja2 | Versioned templates, no prompts hardcoded in business logic |
| Observability | structlog | Structured JSON logs with per-stage ticket_id, latency_ms, decision (OTEL/LangSmith-ready) |
| Deployment | Docker Compose | Single-command orchestration of Ollama + Backend + Frontend |

## Project Structure

```
customerservicecopilot/
|
+-- docker-compose.yml              # Ollama + Backend + Frontend
+-- .env.example                     # Environment variable template
+-- requirements.txt                 # Python dependencies
|
+-- backend/
|   +-- main.py                      # FastAPI app with 23 endpoints
|   +-- config.py                    # Pydantic settings from env vars
|   +-- logging_config.py            # Structured JSON logging (OTEL-ready)
|   +-- models/
|   |   +-- schemas.py               # 20+ Pydantic models (typed contracts between agents)
|   +-- llm/
|   |   +-- ollama_client.py         # Async HTTP client: streaming, JSON-mode, retry, circuit breaker
|   |   +-- embeddings.py            # sentence-transformers wrapper (all-MiniLM-L6-v2)
|   |   +-- reranker.py              # Cross-encoder (ms-marco-MiniLM-L-6-v2) with sigmoid fallback
|   |   +-- prompts/                 # Jinja2 templates (classifier, generator, guardrails, judge, grounding)
|   +-- agents/
|   |   +-- classifier.py            # Multi-label intent + urgency + sentiment with keyword fallback
|   |   +-- retriever.py             # Hybrid search: dense + BM25 + cross-encoder rerank
|   |   +-- generator.py             # Streaming response generation with tone adaptation
|   |   +-- guardrails.py            # Deterministic PII/overpromise + LLM semantic safety check
|   |   +-- escalation.py            # Confidence scorer + suggest/escalate decision logic
|   +-- pipeline/
|   |   +-- graph.py                 # LangGraph StateGraph with router short-circuit
|   +-- data/
|   |   +-- ingest.py                # Markdown chunking + ChromaDB indexing
|   |   +-- knowledge_base/          # 6 shipped KB articles (.md)
|   |   +-- tickets/                 # 10 fixture tickets with resolved responses
|   +-- db/
|   |   +-- database.py              # Async SQLAlchemy engine + session scope
|   |   +-- models.py                # ORM: TicketRecord, EvalScoreRecord, AgentFeedbackRecord
|   +-- evaluation/
|       +-- judge.py                 # 4-dimension LLM-as-judge with reasoning and flag output
|       +-- ragas_eval.py            # RAGAS-style metrics (faithfulness, relevancy, precision, recall)
|       +-- golden_dataset.py        # Golden dataset loader + regression runner with baseline tracking
|       +-- feedback.py              # Edit distance analytics, acceptance rate computation
|       +-- system_eval.py           # Escalation confusion matrix (TP, FP, FN, TN)
|
+-- frontend/
|   +-- package.json
|   +-- vite.config.ts               # Proxy /api/* to backend
|   +-- tailwind.config.js           # Space Grotesk font, custom design tokens
|   +-- src/
|       +-- main.tsx                 # App shell with router (Dashboard + Evaluation)
|       +-- api.ts                   # Type definitions + API base
|       +-- pages/
|       |   +-- Dashboard.tsx        # Agent workspace: input, analysis, reply, feedback
|       |   +-- AdminPage.tsx        # Evaluation dashboard wrapper
|       +-- components/
|       |   +-- TicketQueue.tsx       # Sidebar queue with status filters and decision indicators
|       |   +-- SuggestedReply.tsx    # Editable reply textarea with streaming indicator
|       |   +-- ConfidenceIndicator.tsx   # Color-coded confidence bar (green/amber/red)
|       |   +-- EscalationBadge.tsx       # Suggest/Escalate decision with reason
|       |   +-- ExplanationPanel.tsx      # "Why this answer?" with ranked sources and relevance bars
|       |   +-- FeedbackWidget.tsx        # Accept, Edit & Send, Escalate, Reject with status feedback
|       |   +-- EvalDashboard.tsx         # Score trends, RAGAS panels, feedback stats, confusion matrix
|       +-- hooks/
|           +-- useTicketStream.ts   # SSE streaming hook (POST-based fetch reader for non-GET SSE)
|
+-- evaluation/
|   +-- golden_dataset.json          # 100 curated ticket-response-label triplets (shipped)
|   +-- run_eval.py                  # CLI regression runner with category-level reports
|
+-- scripts/
|   +-- seed_kb.py                   # Index KB articles + past tickets into ChromaDB
|   +-- generate_synthetic_data.py   # Llama-powered synthetic ticket generation
|   +-- build_golden_dataset.py      # Golden dataset builder with category distribution
|
+-- tests/
|   +-- conftest.py                  # Hermetic fixtures (stub Ollama responses)
|   +-- test_classifier.py
|   +-- test_retriever.py
|   +-- test_generator.py
|   +-- test_guardrails.py
|   +-- test_escalation.py
|   +-- test_pipeline_e2e.py
|
+-- docs/images/                     # Application screenshots
```

## Getting Started

### Prerequisites

- **Python 3.11+**
- **Node 20+**
- **Ollama** ([ollama.com/download](https://ollama.com/download))
- **4+ GB RAM** recommended (Llama 3.2 1B is lightweight, runs comfortably on CPU)

### Quick Start

```bash
# 1. Clone the repository
git clone https://github.com/Adeliyio/customer-support-copilot.git
cd customerservicecopilot

# 2. Copy environment config
cp .env.example .env

# 3. Pull the Llama model
ollama pull llama3.2:1b
ollama serve                          # leave running in a separate terminal

# 4. Install Python dependencies
python -m venv .venv
source .venv/bin/activate             # macOS/Linux
# .venv\Scripts\activate              # Windows
pip install -r requirements.txt

# 5. Seed the knowledge base
python -m scripts.seed_kb

# 6. Start the backend
uvicorn backend.main:app --port 8000

# 7. Start the frontend (in another terminal)
cd frontend
npm install
npm run dev

# 8. Open the app
#    Dashboard:  http://localhost:5173
#    Eval:       http://localhost:5173/admin
#    API docs:   http://localhost:8000/docs
```

### Docker Compose (all services)

```bash
docker compose up --build
docker exec -it ollama ollama pull llama3.2:1b    # one-off model pull
```

Backend: http://localhost:8000 · Frontend: http://localhost:5173

### Running the Evaluation Suite

```bash
# Full golden dataset evaluation (100 entries)
python -m evaluation.run_eval

# Quick smoke test
python -m evaluation.run_eval --limit 5

# Single category
python -m evaluation.run_eval --category high_urgency

# Custom pass threshold
python -m evaluation.run_eval --threshold 0.65
```

Every run is recorded in the `golden_eval_runs` SQLite table. Any category whose pass rate regresses by more than 0.05 vs. the prior run is flagged automatically.

### Running Tests

```bash
pytest -q
```

All tests are hermetic; LLM calls are stubbed via `tests/conftest.py`.

## API Reference

### Tickets

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/tickets/process` | POST | Full pipeline with streaming SSE (classification, retrieval, tokens, guardrails, final) |
| `/tickets/classify` | POST | Classifier only (for component testing) |
| `/tickets/retrieve` | POST | Retriever only (for component testing) |
| `/tickets/queue` | GET | List processed tickets with status filters |
| `/tickets/{id}/explanation` | GET | Full "Why this answer?" detail for a processed ticket |
| `/tickets/{id}/feedback` | POST | Agent accepts, edits, rejects, or escalates the suggestion |

### Evaluation

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/eval/scores` | GET | Recent judge + RAGAS scores with pagination |
| `/eval/scores/trends` | GET | Daily score aggregates for trend charts |
| `/eval/judge` | POST | Run the LLM judge on a single ticket+response pair |
| `/eval/re-evaluate` | POST | Re-run judge scoring after negative feedback |
| `/eval/golden-dataset` | GET | Golden dataset metadata and entry list |
| `/eval/golden-dataset/run` | POST | Trigger full regression run (long-running) |
| `/eval/feedback/stats` | GET | Aggregate feedback statistics: acceptance, edit, rejection rates |
| `/eval/feedback/trends` | GET | Feedback counts over time (daily granularity) |
| `/eval/low-scoring` | GET | Lowest-performing tickets, candidates for golden dataset expansion |
| `/eval/calibration` | GET | Confidence vs. judge score correlation data for calibration analysis |
| `/eval/escalation-confusion` | GET | Escalation confusion matrix with precision, recall, accuracy |

### Infrastructure

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Health check including Ollama reachability and model name |
| `/ingest/knowledge-base` | POST | Trigger re-indexing of all KB articles and past tickets |

Full interactive API docs available at `http://localhost:8000/docs` (Swagger UI).

## Database Schema

### SQLite (Postgres-compatible via SQLAlchemy)

```
tickets          -- Processed tickets with full pipeline state serialized as JSON
eval_scores      -- LLM judge (4 dimensions) + RAGAS metrics per response (auto-populated in background)
agent_feedback   -- Agent actions: accept, edit, reject, escalate with edit distance tracking
golden_eval_runs -- Regression run results: pass rate, category breakdown, flagged regressions
```

### ChromaDB

```
Collection: knowledge_base
  Vectors:   384-dim (all-MiniLM-L6-v2)
  Metadata:  doc_id, title, source_type

Collection: past_tickets
  Vectors:   384-dim (all-MiniLM-L6-v2)
  Metadata:  doc_id, title, category
```

## What I Would Change for Production

| Current (Portfolio) | Production Alternative | Why |
|---|---|---|
| Ollama + Llama 3.2 1B | vLLM with Llama 3.1 70B+ behind a load balancer | 10-50x quality improvement with batched inference and GPU acceleration |
| ChromaDB (single-node) | Qdrant cluster with sharding and replication | Horizontal scaling for millions of knowledge base chunks |
| SQLite | PostgreSQL with read replicas + PgBouncer | Concurrent agent workloads, JSONB indexing, production reliability |
| No auth | OAuth 2.0 + RBAC with per-team scoping | Multi-tenant access control for enterprise deployment |
| Background eval via asyncio.create_task | Celery/RQ async queue with dead-letter and retry | Reliable scoring with observability and failure recovery |
| Synchronous KB ingestion | Async ingestion queue with progress tracking | Non-blocking uploads, retry on failure, incremental re-indexing |
| Golden dataset (100 entries) | Continuous evaluation with production traffic sampling | Catch regressions from real-world query distribution, not just curated cases |
| Single cross-encoder | Distilled ColBERT or fine-tuned bi-encoder | Sub-100ms re-ranking at scale without cross-encoder latency |
| React SPA | Next.js with SSR | Faster initial load, better SEO if the dashboard becomes customer-facing |

## Skills Demonstrated

### AI Engineering
- Multi-agent system design with conditional routing and router short-circuit via LangGraph `StateGraph`
- Production RAG architecture: hybrid retrieval (dense + BM25 + cross-encoder reranking) with grounding verification
- Deterministic fallbacks at every LLM call site, including circuit breaker, keyword classifier, and template responses
- Five-layer evaluation harness: LLM-as-judge, RAGAS-style metrics, golden dataset regression, feedback analytics, escalation confusion matrix
- Confidence-scored escalation with calibrated weights and human override tracking
- Dual-layer guardrails: deterministic PII/overpromise regex combined with LLM semantic safety review and response revision
- Prompt engineering for small models: designed specifically for 1B-parameter constraints, avoiding few-shot anchoring and schema copying artifacts

### Full-Stack Engineering
- FastAPI streaming backend delivering tokens via Server-Sent Events for real-time response generation
- React agent dashboard with live SSE streaming, classification visualization, confidence indicator, and source attribution
- Evaluation dashboard: score trends with bar charts, RAGAS metric panels, feedback analytics, calibration scatter plot, confusion matrix
- SQLite schema designed for seamless Postgres migration (async SQLAlchemy 2.0, consistent ORM patterns)
- Docker multi-service orchestration (Ollama + Backend + Frontend) with a single `docker compose up`

### Systems Thinking
- Human-in-the-loop design: AI suggests and the human decides, reflecting product maturity over premature full automation
- Closed feedback loop: agent actions feed back into evaluation analytics; low-scoring tickets surface automatically for dataset expansion
- Background scoring: judge + RAGAS metrics run as asyncio tasks after response delivery, never blocking the agent workflow
- Structured JSON logging with per-stage `ticket_id`, `latency_ms`, and `decision` fields, ready for OTEL or LangSmith export
- Evaluation-driven development: golden dataset built before the pipeline was complete, used to validate each component as it was built

### Reliability Engineering
- Circuit breaker pattern: if Ollama becomes unreachable, the pipeline forces escalation rather than silently failing or hanging
- Retry with exponential backoff + jitter on every LLM call, preventing thundering-herd effects on recovery
- Process-wide inference mutex serializing CPU model calls, because overlapping 1B model requests on CPU thrash the cache and slow every call
- Graceful degradation: every pipeline stage has a deterministic fallback path, so partial failures produce safe outcomes rather than crashes

## License

This project is for portfolio and educational purposes. The codebase is authored by **Tommy** and available under the MIT License.

*Built by **Tommy**, production-grade AI engineering: multi-agent systems with deterministic fallbacks, evaluation-driven development, and human-in-the-loop design. This system does not just generate answers; it measures their quality, catches its own failures, and knows when to ask a human for help.*
