# ADR-005: Agent Failure Handling Strategy

**Status:** Accepted
**Date:** 2025-01-12
**Author:** Dharmendra Singh Baghel

---

## Context

In a multi-agent pipeline, any agent can fail: the LLM API may be down, the search API
may rate-limit, a parsing step may receive malformed input. The system must handle these
failures without crashing, without producing silent wrong outputs, and without requiring
manual intervention for recoverable errors.

Three strategies were evaluated:

---

## Options Evaluated

### Option 1: Raise and Propagate

Agents raise exceptions on failure. The exception propagates through the graph and surfaces
at the API layer as a 500 error.

**Pros:** Simple; exceptions are visible immediately
**Cons:** A failure in the ResearcherAgent crashes the entire pipeline, even if the
AnalystAgent could have done useful work on partial data. The graph terminates without
recording what it had accomplished. No trace is written. No partial report is returned.
The caller gets no information about what went wrong or how far the pipeline got.

In production, this means any transient network error in a 10-second research task causes
a complete failure with no context. Users retry. Costs double.

### Option 2: Catch at Graph Level

A top-level try/except around `graph.invoke()` catches any exception and returns an error
response.

**Pros:** The application never crashes; the graph always terminates
**Cons:** Same problem as Option 1 — partial work is lost; the trace is not written;
the partial results are not returned. The only improvement over Option 1 is that the
server does not return a 500 — it returns a cleaner error message. The root cause is
still invisible.

### Option 3: Catch at Node Level, Route Via Conditional Edges (chosen)

Each agent catches its own exceptions, records them in `state["errors"]`, and returns
the modified state. The conditional edge logic reads `state["errors"]` and decides whether
to continue to the next agent or exit the graph.

**Pros:**
- Partial results are preserved in state even on failure
- Trace events are written for every step that completed before the failure
- The conditional edge implements business logic about when to continue vs. exit
- Each agent's failure is independently classifiable (network failure vs. parsing failure
  vs. budget exceeded vs. quality threshold not met)
- The caller receives a partial result with full context about what succeeded and what failed

**Cons:**
- More verbose agent code (every significant operation is wrapped in try/except)
- The distinction between "error that should stop the pipeline" and "error that should
  not stop the pipeline" must be encoded in the conditional edge logic

---

## Decision

**Catch at node level, log to `state["errors"]`, use conditional edges to route.**

The key rule: **A failing agent updates `state["errors"]` and returns state. It never
raises. The conditional edge decides what to do next.**

This means:
- `BaseAgent._handle_error()` is the only place exceptions become error records
- Agent `run()` methods never raise — they always return state
- Node wrapper functions in `graph.py` have a final try/except that catches any exception
  the agent did not handle internally, adds it to errors, and returns state
- `check_researcher_output()` and `check_analyst_output()` implement the business rules
  about when an error is fatal to the pipeline vs. when the pipeline should continue

---

## Failure Routing Logic

**After ResearcherAgent:**
- `errors` contains researcher errors AND `extracted_findings` is empty → `"failed"` → END
- `errors` contains researcher errors BUT `extracted_findings` is non-empty → `"continue"` → analyst
- `errors` is empty → `"continue"` → analyst

Rationale: The AnalystAgent can work with partial findings. An empty findings list is the
true failure condition, not the presence of errors.

**After AnalystAgent:**
- `filtered_findings` is empty → `"failed"` → END
- `filtered_findings` is non-empty → `"continue"` → writer

Rationale: The WriterAgent cannot produce a useful report from zero filtered findings.
Allowing it to proceed would waste LLM tokens on a worthless output.

---

## Consequences

**Positive:**
- The graph always terminates cleanly — no uncaught exceptions reach the API layer
- Every failure is traceable: the error record includes agent name, action, exception type,
  and message
- Partial results are returned to the caller even on failure — they can see how far the
  pipeline progressed and what partial data was collected
- Retry logic can be implemented at the API layer using the task_id, without re-running
  the entire pipeline (future: LangGraph checkpointing)

**Negative:**
- Every agent method that can fail must explicitly call `_handle_error()` — this is
  discipline-dependent and requires code review enforcement
- Silent failures are possible if an agent catches an exception but does not call
  `_handle_error()` — mitigated by the node-level wrapper in `graph.py`
- `state["errors"]` grows as a list — a pipeline with many retries will accumulate many
  error records, which need to be summarised in the API response
