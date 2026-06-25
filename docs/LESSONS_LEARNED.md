# Lessons Learned: Production Multi-Agent Systems

*Dharmendra Singh Baghel — drawn from two production deployments:
Multi-Agent Risk & Compliance Monitoring Platform (2015–2016) and
AI-Driven Market Intelligence Platform (2025).*

---

These are not hypothetical edge cases. Every failure described here happened in production,
with real business consequences. I am writing this in first person because these lessons came
from my own mistakes — or from watching the mistakes happen under my watch. Engineering
post-mortems are only valuable if they are honest.

---

## Lesson 1: Agents That Loop

In the 2025 Market Intelligence Platform, our AnalystAgent entered a reasoning loop when
the findings it received contained contradictory signals at a particularly high rate. The
agent was designed to re-request clarification from upstream when it encountered strong
contradictions. What we had not anticipated was a scenario where the upstream source —
a third-party news aggregator — had gone stale and was returning cached data from six months
earlier. Every clarification request returned the same contradictory data. The agent retried.
And retried. And retried.

At 70B parameter model inference costs, the financial impact was immediate. The alert came
from our billing dashboard, not our monitoring system — which told us something important
about where our observability gaps were.

**The fix was not a code fix. It was a state design fix.**

We added a `max_iterations` counter to the shared pipeline state. Every time the AnalystAgent
requested a re-evaluation cycle, it incremented the counter. The conditional edge logic in the
orchestrator checked this counter before routing back to the analyst: if `max_iterations >= 3`,
exit to writer with whatever filtered findings existed. The agent never saw the counter — it
was a constraint enforced at the graph topology level, not inside the agent's own logic.

This distinction matters. An agent that enforces its own termination condition can be
overridden by bugs in its own reasoning. A graph that enforces termination at the edge level
cannot be bypassed by the agent, because the agent never gets the chance to override it.

**Rule derived:** Every agent loop in production must have a hard termination condition
enforced at the graph level, not inside the agent. State carries the counter. The graph
edge enforces the ceiling.

---

## Lesson 2: State Mutation Bugs

In the early architecture of the 2025 platform, we made the mistake of allowing agents to
communicate by calling each other's methods directly. The ResearcherAgent held a reference
to the AnalystAgent and called its `update_findings()` method to pass data. We thought this
was clean and explicit. It was neither.

When we moved to an async execution model to speed up parallel research tasks, we
immediately hit a race condition. Two researcher subtasks were completing at nearly the same
time. Both called `update_findings()` on the same AnalystAgent instance. The second write
silently overwrote the first. We lost half our research data with no error, no exception,
no log entry — because overwriting is not an error in Python. It is the default.

We spent three days debugging this before finding the root cause via trace replay.

**The fix was architectural, not tactical.**

We banned all direct agent-to-agent method calls entirely. Every piece of data that moves
between agents must travel through the shared typed state. An agent may read any field in the
state. An agent may only write to its own designated fields. This rule is now documented in
AGENT_CONTRACTS.md and enforced by code review — not by the runtime.

The secondary benefit was unexpected: the system became significantly easier to test.
Because agents communicate only through state, you can unit-test any agent by constructing
a realistic state dict and passing it directly. No mocking of inter-agent dependencies
required.

**Rule derived:** In multi-agent systems, each agent must own exactly one set of state fields
and never write to another agent's fields. Shared mutable objects between agents are a
production defect waiting to surface.

---

## Lesson 3: LLM Output Parsing Failures

This failure happened in both production systems, in different forms, and I am still
embarrassed that we had to learn it twice.

In the 2025 platform, the AnalystAgent was asked to return a JSON object containing the
scored findings. The first time we deployed this, the LLM returned valid JSON. The second
deployment, the same prompt returned JSON wrapped in markdown code fences (` ```json ... ``` `).
The third deployment, on a particularly difficult topic, the LLM returned a paragraph
explaining why it was unable to structure the output as requested.

Each of these responses caused a `json.JSONDecodeError` in production, crashing that agent
run silently — the exception was caught at the top level and logged, but the state was not
updated, and the downstream agents produced empty or misleading output.

**The fix had four parts:**

1. **Always strip code fences** before attempting to parse LLM output as structured data.
   `re.sub(r'```[a-z]*\n?', '', raw_output)` handles 95% of cases.

2. **Always provide a fallback parser.** If the numbered list parser fails, try the
   newline-split fallback. If that fails, return a single-item list with the raw text.
   Never let a parsing failure become a silent empty list.

3. **Always validate with Pydantic before using LLM output.** If the LLM claims to return
   a JSON object conforming to your schema, instantiate the Pydantic model immediately after
   parsing. A validation error is infinitely more debuggable than downstream logic operating
   on malformed data.

4. **Never trust raw LLM output as structured data.** This sounds obvious in retrospect.
   It was not obvious when we were moving fast. The LLM is a probabilistic text generator —
   its outputs are sentences that *look like* JSON, not JSON files that happen to be
   human-readable. Treat them accordingly.

**Rule derived:** Every LLM output that your code will parse must go through: strip fences
→ attempt primary parse → fallback parse → Pydantic validation → use. If any step fails,
log the raw output and return a safe default. Never raise from a parsing step.

---

## Lesson 4: Cost Runaway in Agentic Loops

In the 2015–2016 Risk & Compliance Platform, before LLM costs were the concern (we were
using rule-based NLP then), the equivalent failure was excessive API calls to third-party
data providers. In 2025, the cost vector changed but the underlying failure mode was
identical.

A misconfigured retry condition in the ResearcherAgent caused it to retry on network
timeouts without a backoff ceiling. The condition was:

```python
while not results and retries < max_retries:
    results = search(topic)
    retries += 1
```

The bug: `max_retries` was being read from a config value that had been accidentally set
to `None` by a deployment configuration error. In Python, `retries < None` raises a
`TypeError` — but we were catching all exceptions in the retry loop body, not the condition.
The `TypeError` was caught, treated as a search failure, and the loop continued indefinitely.

The agent retried 47 times over 23 minutes before the on-call engineer noticed the billing
alert. At inference costs for a 70B parameter model, this was not a trivial event.

**The production fixes we implemented:**

1. **Hard token budget per task_id.** Every task is assigned a maximum token budget at
   creation time. A middleware layer tracks cumulative tokens consumed for the task and
   raises a `BudgetExceededError` if the limit is hit. The graph catches this error at the
   top-level node wrapper and exits cleanly.

2. **Circuit breaker after N LLM errors in one task.** Three consecutive LLM failures in
   a single task trigger a circuit-open state for that task. Subsequent LLM calls for that
   task fail immediately without hitting the API.

3. **All agent retries logged to an alert channel.** Any retry event — not just failures —
   generates an observability event. A retry that fires more than twice in one minute is
   escalated to Slack. This catches misconfigured retry conditions before they become
   billing incidents.

4. **Config validation at startup.** `max_retries`, `max_iterations`, and all integer
   constraints are validated as non-None positive integers at application startup, not
   at first use. A `None` value now causes the application to refuse to start.

**Rule derived:** Any loop that can call an external API — LLM or otherwise — must have a
hard ceiling enforced by the runtime, not by the loop logic. The loop logic can be wrong.
The runtime ceiling cannot be bypassed by the loop.

---

## Lesson 5: Trace Files Saved Our Debugging

This is not a failure story. It is an anti-failure story — a case where an investment in
observability infrastructure paid back its cost in the first serious production incident.

Three weeks after the 2025 Market Intelligence Platform went live, a client reported that
the research report on a specific topic contained a conclusion that contradicted the source
material. The claim in the report was attributed to a source that, when you actually read it,
said the opposite.

Without traces: this debugging exercise would have required us to re-run the exact topic
(which might produce different search results), reconstruct the original state from memory,
and guess at which agent introduced the error.

With traces: we had a JSONL file containing every agent action, every input and output
summary, every score, every LLM call input for that specific task_id. We loaded the trace
file into a Jupyter notebook. Within 20 minutes we had identified the root cause: the
AnalystAgent's contradiction parser had silently failed on a malformed LLM response (see
Lesson 3), returned an empty list, and the WriterAgent had interpreted the absence of
contradictions as confirmation that all sources agreed — and synthesised a conclusion from
the wrong source without flagging the conflict.

The fix took two hours. The debugging took 20 minutes. Without traces, the debugging
alone would have taken the better part of a day — and we might not have found the exact
failure path at all.

**Observability is not optional in agentic systems. It is the product.**

A research pipeline that produces a report is a product. A research pipeline that produces
a report *and* a complete audit trail of how that report was produced is a trustworthy product.
In regulated industries — financial services, healthcare, legal — the audit trail is often
more valuable to the client than the report itself.

**Rule derived:** Every agent action must be recorded as a structured trace event before and
after execution. Trace files must be:
- Human-readable (JSONL, not binary)
- Self-contained per task (one file per task_id)
- Stored independently of the application database (flat files survive database failures)
- Replayable offline without the running application

If you skip traces to ship faster, you will spend more time debugging the first serious
production incident than you saved by skipping them.

---

## Summary Table

| # | Failure Mode | Where It Bit Us | Fix Level |
|---|---|---|---|
| 1 | Agent reasoning loop | 2025 market intelligence platform | State design — graph-level ceiling |
| 2 | Concurrent state mutation | 2025 async refactor | Architecture — state ownership rules |
| 3 | LLM output parsing | Both platforms | Defensive parsing pipeline |
| 4 | Cost runaway in retry loop | 2025 production | Runtime budget + circuit breaker |
| 5 | No traces (avoided via investment) | Both platforms | Observability-first design |

None of these failures were caused by the LLM producing wrong answers.
All of them were caused by engineering assumptions that turned out to be wrong.
Build the infrastructure that lets you find and fix those assumptions quickly.
