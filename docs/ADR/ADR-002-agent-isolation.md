# ADR-002: Agent Isolation — Communication Via State Only

**Status:** Accepted
**Date:** 2025-01-10
**Author:** Dharmendra Singh Baghel

---

## Context

In the initial design, agents were allowed to call each other's methods directly.
The ResearcherAgent held a reference to the AnalystAgent and called `update_findings()`.
The AnalystAgent called back into the ResearcherAgent to request additional searches.

This led to three concrete problems:
1. Changing the AnalystAgent's interface broke the ResearcherAgent
2. Adding async execution caused race conditions on shared mutable objects
3. Unit testing any agent required mocking the other agents it depended on

---

## Decision

All inter-agent communication must occur exclusively through the shared `ResearchState`.

**Rules:**
1. An agent may READ any field in the state
2. An agent may WRITE ONLY to its own designated output fields (defined in AGENT_CONTRACTS.md)
3. An agent may never hold a reference to another agent instance
4. An agent may never call a method on another agent

These rules are enforced by code review, not by the runtime.

---

## Why Not Allow Read-Only Cross-Agent References?

Even read-only references create temporal coupling. If AgentB reads directly from AgentA's
internal state (not from the shared ResearchState), then AgentB's behaviour depends on
AgentA still being alive and in a consistent state. In an async or distributed execution
model, AgentA may have been garbage collected, checkpointed, or running on a different
process when AgentB tries to read from it.

Routing all communication through the state means the state is the only temporal dependency.
The state is serialisable, checkpointable, and inspectable. Agent instances are not.

---

## Consequences

**Positive:**
- Any agent can be unit-tested by constructing a state dict and calling `agent.run(state)`
  — no other agent instances needed
- Agents can be deployed on separate processes or machines without changing their code
- Adding a new agent requires only adding new state fields and a new node — no existing
  agent code changes
- State at every transition point is fully inspectable for debugging

**Negative:**
- The ResearchState schema grows as more agents are added — it becomes a large TypedDict
- Engineers must consult AGENT_CONTRACTS.md to understand which fields each agent owns
- State field naming discipline matters: `key_insights` vs `analyst_insights` both mean
  the same thing but one follows the convention and one doesn't

**Mitigation:**
- AGENT_CONTRACTS.md is the canonical reference for field ownership
- Field names in ResearchState include comments explaining which agent owns each field
- Code review checks that agents only write to their own fields
