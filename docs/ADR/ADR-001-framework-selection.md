# ADR-001: Orchestration Framework Selection

**Status:** Accepted
**Date:** 2025-01-10
**Author:** Dharmendra Singh Baghel

---

## Context

We need an orchestration framework to manage a multi-agent pipeline where three specialised
agents pass typed state between each other in a defined sequence with conditional routing.
The framework must support explicit state management, production observability, and clean
error handling at every transition.

---

## Options Evaluated

| Framework | Pros | Cons |
|---|---|---|
| **LangGraph** | Full graph control; explicit typed state; production-ready; conditional edges; LangSmith integration; active Anthropic/LangChain maintenance | Steeper learning curve than abstraction-heavy alternatives; requires understanding graph topology concepts |
| **CrewAI** | Simple syntax; fast to demo; role-based agent definitions are intuitive | Black-box internals; difficult to inspect or override state transitions; limited conditional routing; hard to debug when agents fail silently |
| **AutoGen** | Microsoft-backed; strong multi-agent conversation patterns; active research community | Conversation-first model is the wrong primitive for a structured pipeline; state management is implicit in conversation history; difficult to enforce typed data contracts between agents |
| **Custom framework** | Complete control over every behaviour; no dependency on third-party opinions | Not worth rebuilding graph traversal, state management, checkpointing, and async execution from scratch; maintenance burden exceeds benefit for a three-agent pipeline |
| **LangChain LCEL** | Already a dependency; composable chains; streaming support | Chains are linear; no conditional branching; no typed state graph; designed for single-chain patterns, not multi-agent coordination |

---

## Decision

**LangGraph.**

The primary reason: LangGraph is the only option that gives us explicit, inspectable,
type-safe state transitions as a first-class concept. Every other framework either hides
state management (CrewAI, AutoGen) or does not have a state machine model at all (custom,
LCEL).

For a compliance and intelligence pipeline where every agent decision must be auditable,
hiding state is not acceptable. We need to know exactly what state each agent received,
what it produced, and what routing decision was made. LangGraph makes this explicit.

The steeper learning curve is a one-time cost for the team. The operational benefits —
inspectable state, conditional edges, checkpointing, LangSmith integration — compound over
the lifetime of the system.

---

## Consequences

**Positive:**
- Full visibility into agent state at every transition
- Conditional edges allow clean early-exit on failure without exception propagation
- LangSmith provides production trace management without custom infrastructure
- Checkpointing enables human-in-the-loop workflows and resume-after-failure
- Swapping individual agents requires only changing the node function; graph topology unchanged

**Negative:**
- Engineers new to LangGraph need to understand StateGraph, TypedDict state, and the
  distinction between node functions and edge conditions before being productive
- LangGraph's API evolves rapidly; version pinning is required for production stability
- More boilerplate than CrewAI for simple linear pipelines

**Mitigation for negative consequences:**
- AGENT_CONTRACTS.md and this ADR document reduce onboarding friction
- requirements.txt pins the LangGraph version
- The investment in learning LangGraph is amortised across the growing number of
  agentic use cases in the organisation
