# Architecture: Multi-Agent Orchestration Framework

*Dharmendra Singh Baghel — based on patterns from the Multi-Agent Risk & Compliance
Monitoring Platform (2015–2016) and AI-Driven Market Intelligence Platform (2025).*

---

## 1. Why Multi-Agent Over Single-Agent

The fundamental argument for multi-agent architecture is the same argument we make for
microservices over monoliths: separation of concerns at the execution boundary.

A single-agent system that researches, analyses, and writes would face a core tension:
the skills required to fetch and clean raw web data (resilience to malformed HTML, rate
limiting, URL normalisation) are entirely different from the skills required to score and
filter findings (statistical judgement, domain expertise weighting), which are in turn
different from the skills required to compose a professional written report (narrative
structure, citation discipline, executive communication style).

When all three responsibilities live in one agent with one prompt, that prompt becomes
increasingly complex over time as edge cases accumulate. You end up with a God Agent that
knows everything and does everything — and when it fails, you cannot tell which of its
three concerns caused the failure.

The multi-agent design applied here separates these concerns into three specialised agents
with explicit input/output contracts. Each agent can be tested, upgraded, replaced, and
debugged independently. The ResearcherAgent can be swapped for one that uses Tavily
instead of DuckDuckGo without touching the AnalystAgent. The AnalystAgent's scoring
algorithm can be changed without touching the WriterAgent. This is the practical value
of the separation — not theoretical cleanliness, but operational flexibility.

---

## 2. LangGraph State Machine Design

LangGraph models the pipeline as a directed graph where nodes are computation units and
edges define the valid transitions between them. The shared state is the only communication
channel between nodes.

The choice of TypedDict over a raw dict was deliberate. A TypedDict defines the expected
shape of the state at the type-checker level. Any agent that tries to read a field that
does not exist in the schema, or write to a field with the wrong type, can be caught by
mypy or pyright before the code runs. In an agentic system where failures are hard to
reproduce, catching type errors at development time is worth the investment.

The state is treated as immutable by convention. Each agent receives the current state,
creates an internal copy, modifies the copy, and returns the modified copy. LangGraph
merges the returned dict into the canonical state. This means no agent holds a reference
to the "live" state — there is no live state between transitions. The state only exists
in full during a transition, and between transitions it is the property of the graph.

This immutability convention is what makes the trace files useful for replay: if you
capture the state after each transition (which the trace events partially represent),
you can reconstruct the full execution history deterministically.

---

## 3. Agent Isolation Principle

The hardest invariant to maintain in a multi-agent system is: agents do not communicate
with each other directly.

Every intuition pushes against this. It seems natural for the AnalystAgent to call a method
on the ResearcherAgent to request additional data. It seems efficient. It is a trap.

Direct agent-to-agent calls create hidden dependencies that are invisible in the graph
topology. They create shared mutable state that is not tracked by the orchestrator. They
create execution order dependencies that become implicit rather than explicit. And critically,
they make it impossible to replay a single agent in isolation for debugging, because the
agent depends on the live state of another agent that no longer exists in the replay context.

The rule we enforce: an agent may read any field in the state. An agent may only write to
its own designated output fields. This rule is documented in AGENT_CONTRACTS.md, which
serves as the API contract for the agent system.

If the AnalystAgent needs more data than the ResearcherAgent provided, the correct fix is
to redesign the ResearcherAgent to provide more data — not to create a callback channel
between the two. The contract forces this architectural conversation to happen explicitly.

---

## 4. The Three-Agent Contract

**ResearcherAgent guarantees:**
- `raw_search_results` is a list of dicts with title, url, snippet keys (may be empty)
- `extracted_findings` is a list of dicts with url, title, sentences, source_index keys
- `current_agent` is set to "analyst" on both success and failure
- Any search or extraction failures are recorded in `errors` without raising

**AnalystAgent guarantees:**
- `scored_findings` contains every element from `extracted_findings` with added score fields
- `filtered_findings` contains only scored findings with combined_score >= 0.40
- `key_insights` is a list of strings (may be empty if findings insufficient)
- `contradictions` is a list of strings (empty list, not null, if none found)
- `current_agent` is set to "writer" on both success and failure

**WriterAgent guarantees:**
- `report_markdown` is a non-empty string (uses fallback report if LLM fails)
- `report_metadata` contains word_count, source_count, section_count, generated_at
- `status` is set to "completed"
- The report contains at least a basic structure even when source material is thin

These guarantees are what allow the conditional edge logic to make meaningful routing
decisions. The ResearcherAgent's guarantee that errors are recorded in `errors` (not
raised) is what allows `check_researcher_output()` to distinguish between "search returned
zero results" (continue) and "search crashed and left zero extracted findings" (exit early).

---

## 5. Conditional Edge Logic

The conditional edges in the graph (`check_researcher_output` and `check_analyst_output`)
implement two distinct policies:

**Policy 1: Continue despite partial researcher failures.**
If the ResearcherAgent encountered errors but still extracted some findings, we continue.
Partial data is better than no report. The AnalystAgent will score and filter whatever
it receives, and the WriterAgent will note in its report that data was incomplete.

**Policy 2: Exit early when the Analyst produces nothing.**
If the AnalystAgent filtered all findings below threshold (all scores < 0.40), we exit
rather than calling the WriterAgent with an empty findings list. A WriterAgent given nothing
to write from will produce a low-quality report regardless of how good the LLM is.
It is better to return a clear failure status than to return a confidently-worded empty report.

This asymmetry — continue on partial researcher failure, exit on complete analyst failure —
reflects the different downstream impact. Partial research gives the writer something to work
with. Zero filtered findings gives the writer nothing, and allowing the writer to proceed
would waste LLM tokens on a worthless output.

---

## 6. Observability Design

Every agent action is recorded as a structured JSONL event before and after execution.
This is not logging — logging is for debugging the current run. Tracing is for replaying
and auditing past runs.

The design requirements for the trace system:
- Self-contained per task (one file per task_id, not one file per agent)
- Human-readable without tooling (JSONL, not binary, not database rows)
- Replayable offline (no runtime dependencies in the trace format)
- Append-only (trace events are never deleted or modified after writing)

The `print_live_trace()` method in AgentTracer uses `rich` to print colored agent events
to the terminal in real time. This serves a different purpose from the JSONL files: it
provides immediate visual feedback to developers and clients watching the system run.
When a client sees the pipeline execute in their terminal — ResearcherAgent searching,
AnalystAgent scoring, WriterAgent composing — they understand the architecture intuitively
without reading documentation.

The two observability outputs serve two different audiences: the JSONL files serve the
engineer debugging a production failure; the rich console output serves the stakeholder
evaluating the system.

---

## 7. Tool Design Philosophy

Every tool in this system is stateless, LLM-free, and independently testable.

**Stateless:** Tools hold no instance state between calls. SearchTool.search() opens a
fresh DDGS connection on every call. TextExtractor.extract_key_sentences() is a pure
function from text to list of strings. Scorer.score() is a pure function from finding to
score dict. This means tools can be called from any context — agents, tests, scripts,
notebooks — without initialisation overhead.

**LLM-free:** Tools do not call LLMs. The separation of tool logic from LLM calls is
critical for cost control. A tool is called potentially once per source per research task.
An LLM call at tool level would multiply costs by the number of sources. Instead, tools
do deterministic preprocessing and the LLMs are called once at the agent level with
consolidated data.

**Independently testable:** Because tools are stateless and LLM-free, you can write
complete test coverage for them without any mocking. The test suite verifies every scoring
formula, every sentence extraction heuristic, every edge case — without a network connection
or API key. This makes tests fast, reliable, and runnable in CI without secrets.

---

## 8. Production Evolution: Scaling to 10+ Agents

The current three-agent linear pipeline is the simplest viable architecture. A production
system at scale would extend it in these directions:

**Parallel research branches:** The ResearcherAgent currently runs a single search query.
In production, we ran multiple parallel researcher subtasks — one per data source type
(news, academic papers, regulatory filings, social media). LangGraph supports fan-out via
parallel branches that merge back into a common AnalystAgent. The state schema would need
to accumulate findings from multiple research branches.

**Human-in-the-loop insertion:** LangGraph's `interrupt_before` mechanism allows the graph
to pause after a node and await human input. In practice, we pause after the AnalystAgent:
a human reviewer sees the key insights and filtered findings before the WriterAgent runs.
If the reviewer marks the insights as inaccurate, the analyst node re-runs with a correction
hint. This is essential for regulated use cases where human sign-off is required before
a report is generated.

**Specialised sub-agents:** The WriterAgent in this POC produces one generic report format.
In production, separate writer agents handle different output formats: executive summary
(200 words), full analyst report (2,000 words), regulatory disclosure draft (template-bound),
data extract (structured JSON for downstream systems). Each writer is a specialised agent
with a different system prompt and output schema.

**Asynchronous execution and queuing:** The current API is synchronous — the request blocks
until the report is ready. In production, POST /research returns a task_id immediately and
the pipeline runs in a background worker. Clients poll GET /status/{task_id} or subscribe
to a webhook for completion. Redis or SQS provides the queue; Celery or ARQ provides the
worker. This pattern is described in detail in docs/PRODUCTION_NOTES.md.
