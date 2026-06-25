# Multi-Agent Orchestration Framework

A production-pattern enterprise research pipeline where three specialised AI agents
collaborate autonomously via a LangGraph state machine.

**Built by Dharmendra Singh Baghel** — based on two production systems:
- Multi-Agent Risk & Compliance Monitoring Platform (2015–2016)
- AI-Driven Market Intelligence Platform (2025)

> *"In production, these agents processed security scan outputs, vulnerability reports,
> and financial market signals autonomously."*

---

## What It Does

You send a research topic. Three agents collaborate:

```
[ResearcherAgent] ──▶ [AnalystAgent] ──▶ [WriterAgent]
   Web search           Score + filter      Structured
   Key sentences        Key insights        Markdown report
   4–5 sources          Contradictions      With citations
```

You get back a structured research report, key insights, source reliability scores,
and a full agent execution trace — all from a single API call.

**Watch it run live in your terminal while the server is running:**
```
[16:30:44] [ResearcherAgent] ▶ researcher_started — topic='AI agents in enterprise software'
[16:30:47] [ResearcherAgent] ✓ search_complete — 4 results found  (3214ms)
[16:30:47] [ResearcherAgent] ✓ researcher_complete — extracted 4 findings — handing off to analyst
[16:30:47] [AnalystAgent]    ▶ analyst_started — 4 findings to evaluate
[16:30:47] [AnalystAgent]    ✓ filtering_complete — 4 → 4 findings passed threshold
[16:30:52] [AnalystAgent]    ✓ insights_extracted — 5 key insights extracted  (4821ms)
[16:30:55] [AnalystAgent]    ✓ analyst_complete — handing off to writer
[16:30:55] [WriterAgent]     ▶ writer_started — topic='AI agents in enterprise software'
[16:31:07] [WriterAgent]     ✓ writer_complete — pipeline complete — 426 words, 4 sources
```

---

## Tech Stack

| Component | Technology |
|---|---|
| Agent orchestration | LangGraph (StateGraph) |
| LLM | Groq LLaMA 3.3 70B — `llama-3.3-70b-versatile` (free tier) |
| Primary search | DuckDuckGo (no API key) |
| Fallback search | Wikipedia REST API (no API key, always available) |
| API layer | FastAPI |
| State schema | TypedDict (LangGraph native) |
| Validation | Pydantic v2 |
| Console output | rich |
| Tests | pytest |

**No paid APIs required.** One free Groq key is all you need.

---

## Quickstart

### 1. Clone and set up

```bash
git clone <repo-url>
cd multi-agent-orchestration-framework

# Create a virtual environment (required — system Python is externally managed)
python3 -m venv .venv
source .venv/bin/activate        # Linux / macOS
# .venv\Scripts\activate         # Windows

pip install -r requirements.txt
```

### 2. Configure environment

```bash
cp .env.example .env
```

Open `.env` and add your Groq API key:
```
GROQ_API_KEY=gsk_your_key_here
GROQ_MODEL=llama-3.3-70b-versatile
```

> Get a **free** Groq API key at **https://console.groq.com** — no credit card required.

### 3. Start the API

```bash
uvicorn app.main:app --reload --port 8000
```

You should see:
```
Multi-Agent Orchestration Framework starting up
Agents: ResearcherAgent → AnalystAgent → WriterAgent
OrchestratorRunner ready — API is live
```

### 4. Run a research task

```bash
curl -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"topic": "AI agents in enterprise software 2025"}'
```

Example response:
```json
{
  "task_id": "b990ad3a-21c4-4313-8432-6be3df8676ca",
  "status": "completed",
  "report": "## Executive Summary\nAI agents are transforming enterprise software...",
  "insights": [
    "AI agents can pursue goals and take actions with varying degrees of autonomy.",
    "Codex by OpenAI handles software engineering tasks such as writing and fixing code.",
    "80% of enterprises will use generative AI APIs by 2026 per Gartner."
  ],
  "sources": [
    {"title": "AI agent", "url": "https://en.wikipedia.org/wiki/AI_agent", "combined_score": 0.82}
  ],
  "latency_ms": 22800
}
```

> Each request takes **15–25 seconds** (web search + 3 Groq LLM calls).

### 5. View the agent trace

Use the `task_id` from step 4:

```bash
curl http://localhost:8000/api/v1/trace/b990ad3a-21c4-4313-8432-6be3df8676ca
```

### 6. Check task status

```bash
curl http://localhost:8000/api/v1/status/b990ad3a-21c4-4313-8432-6be3df8676ca
```

### 7. Health check

```bash
curl http://localhost:8000/health
# {"status": "ok", "version": "1.0.0", "agents": ["researcher", "analyst", "writer"]}
```

### 8. Interactive API browser

Open in your browser while the server is running:
```
http://localhost:8000/docs
```

Swagger UI — click **Try it out** on any endpoint to run requests from the browser.

### 9. Run tests

```bash
pytest tests/ -v
# 43 tests, all pass — no Groq key needed (tests use mocks)
```

---

## API Reference

| Endpoint | Method | Description |
|---|---|---|
| `GET  /health` | GET | Service health, version, and agent list |
| `POST /api/v1/research` | POST | Run the full research pipeline for a topic |
| `GET  /api/v1/trace/{task_id}` | GET | Full chronological agent execution trace |
| `GET  /api/v1/status/{task_id}` | GET | Lightweight status check (completed / failed / running) |

### POST /api/v1/research — request body

| Field | Type | Rules |
|---|---|---|
| `topic` | string | Required. Min 5 chars, max 200 chars. Not blank. |

### POST /api/v1/research — response fields

| Field | Description |
|---|---|
| `task_id` | UUID — use this to retrieve the trace or status |
| `status` | `"completed"` or `"failed"` |
| `report` | Full research report in Markdown |
| `report_metadata` | `{word_count, source_count, section_count, generated_at}` |
| `insights` | Up to 5 key facts extracted by the AnalystAgent |
| `contradictions` | Conflicting claims found across sources (may be empty) |
| `sources` | Scored citations: `{title, url, reliability_score, relevance_score, combined_score}` |
| `agent_trace` | Every agent action with timestamps and latency |
| `errors` | Any non-fatal errors encountered during the run |
| `latency_ms` | Total pipeline wall-clock time |

---

## Project Structure

```
multi-agent-orchestration-framework/
│
├── app/
│   ├── config.py               # Pydantic settings — reads .env
│   ├── main.py                 # FastAPI app entry point
│   │
│   ├── state/
│   │   └── research_state.py   # TypedDict schema shared by all agents
│   │
│   ├── agents/
│   │   ├── base_agent.py       # Abstract base: _log_action, _handle_error
│   │   ├── researcher_agent.py # Web search + key sentence extraction
│   │   ├── analyst_agent.py    # Scoring + filtering + LLM insights
│   │   └── writer_agent.py     # LLM report composition
│   │
│   ├── tools/                  # Stateless, LLM-free, independently testable
│   │   ├── search_tool.py      # DuckDuckGo + Wikipedia fallback
│   │   ├── text_extractor.py   # Sentence scoring and extraction
│   │   └── scorer.py           # Domain reliability + keyword relevance
│   │
│   ├── orchestrator/
│   │   ├── graph.py            # LangGraph StateGraph wiring
│   │   ├── conditions.py       # Conditional edge routing logic
│   │   └── runner.py           # OrchestratorRunner — API entry point
│   │
│   ├── llm/
│   │   └── groq_client.py      # Groq wrapper — swap here to change LLM provider
│   │
│   ├── observability/
│   │   └── tracer.py           # JSONL trace writer + rich console output
│   │
│   └── api/
│       ├── schemas.py          # Request / response Pydantic models
│       └── routes/             # research.py, trace.py, status.py
│
├── tests/                      # 43 tests — agents, tools, graph, API
├── traces/                     # Auto-created per-task JSONL trace files
├── reports/                    # Auto-created per-task Markdown reports
├── examples/                   # Pre-generated sample trace + report
└── docs/
    ├── ARCHITECTURE.md         # Design decisions (700+ words)
    ├── AGENT_CONTRACTS.md      # Input/output contract for every agent
    ├── PRODUCTION_NOTES.md     # What changes before production deployment
    ├── LESSONS_LEARNED.md      # Five production failure analyses ⭐
    └── ADR/                    # Five architecture decision records
```

---

## How the Three Agents Work

### ResearcherAgent
Searches the web for the research topic using DuckDuckGo. If DuckDuckGo is rate-limited
(common on server/cloud IPs), automatically falls back to the Wikipedia REST API — which
is always available, free, and requires no API key.

Extracts the most information-dense sentences from each source using a pure-Python scoring
algorithm (sentence length + numbers/dates + proper nouns).

**Owns:** `raw_search_results`, `extracted_findings`

### AnalystAgent
Scores every finding on two dimensions:
- **Reliability** — based on source domain (`.gov`, `.edu`, Reuters, Gartner = higher)
- **Relevance** — keyword overlap between the topic and the finding text

Filters out findings below a combined score of 0.40. Then makes two Groq LLM calls:
one to extract 5 key insights, one to identify contradictions across sources.

**Owns:** `scored_findings`, `filtered_findings`, `key_insights`, `contradictions`

### WriterAgent
Makes one Groq LLM call to compose a professional 400–600 word Markdown report with
five sections: Executive Summary, Key Findings, Analysis, Contradictions & Caveats, Sources.

If the LLM call fails, falls back to a minimal report compiled directly from state data —
the pipeline always returns something rather than nothing.

**Owns:** `report_markdown`, `report_metadata`, `status`

---

## Search Backend Notes

The system uses **two search backends in sequence**:

1. **DuckDuckGo** (primary) — three internal backends tried: `api` → `html` → `lite`
2. **Wikipedia REST API** (automatic fallback) — used when DuckDuckGo is rate-limited

DuckDuckGo often blocks requests from datacenter / server IPs. Wikipedia never does.
In local development environments DuckDuckGo usually works fine.

To use a production-grade search API (Tavily, SerpAPI), replace `app/tools/search_tool.py`
only — no other file changes needed. See `docs/PRODUCTION_NOTES.md`.

---

## Key Design Decisions

1. **Typed state over raw dict** — `TypedDict` gives IDE autocomplete and mypy checking.
   A typo in a field name fails at type-check time, not silently at runtime.

2. **Agents communicate only through state** — No direct method calls between agents.
   Each agent can be unit-tested by passing a state dict directly — no mocking needed.

3. **Tools are stateless and LLM-free** — `SearchTool`, `TextExtractor`, `Scorer` make
   zero LLM calls. Tool tests are fast, free, and require no API key.

4. **Failures are recorded, not raised** — Agents catch errors, write to `state["errors"]`,
   and return state. Conditional edges decide whether to continue or exit. The graph
   always terminates cleanly, always returns partial results.

5. **One LLM client file** — Swapping Groq for OpenAI/Claude is a change in one file:
   `app/llm/groq_client.py`. Nothing else in the codebase knows which LLM is being used.

---

## Read These Docs

| Document | What it covers |
|---|---|
| [LESSONS_LEARNED.md](docs/LESSONS_LEARNED.md) | Five first-person production failure analyses — the most important file |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Why every design decision was made |
| [AGENT_CONTRACTS.md](docs/AGENT_CONTRACTS.md) | Exact input/output contract for each agent |
| [PRODUCTION_NOTES.md](docs/PRODUCTION_NOTES.md) | What changes before deploying to production |
| [ADR/](docs/ADR/) | Five architecture decision records (framework, isolation, state, LLM, failures) |

---

## Example Topics

```bash
curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"topic": "large language models in healthcare 2025"}'

curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"topic": "central bank digital currencies adoption"}'

curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"topic": "quantum computing enterprise applications"}'

curl -s -X POST http://localhost:8000/api/v1/research \
  -H "Content-Type: application/json" \
  -d '{"topic": "AI chip market competition NVIDIA AMD 2025"}'
```

---

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| `model_decommissioned` error | Groq deprecated the model name | Ensure `.env` has `GROQ_MODEL=llama-3.3-70b-versatile` |
| `0 results found` in trace | DuckDuckGo rate-limited this IP | System auto-falls back to Wikipedia — no action needed |
| `address already in use` on port 8000 | Another service on that port | Use `--port 8001` (or any free port) |
| `422 Unprocessable Entity` on `/research` | Topic too short, too long, or blank | Topic must be 5–200 non-blank characters |
| All tests pass but API returns errors | `.env` file missing or wrong key | Run `cp .env.example .env` and add your Groq key |

---

## Get Your Free Groq API Key

1. Go to **https://console.groq.com**
2. Sign up — free, no credit card required
3. Navigate to **API Keys** → **Create API Key**
4. Copy the key and add it to `.env`:
   ```
   GROQ_API_KEY=gsk_your_key_here
   GROQ_MODEL=llama-3.3-70b-versatile
   ```

The free tier provides access to LLaMA 3.3 70B — sufficient for development and
demonstration. No cost, no rate-limit worries for typical usage.
