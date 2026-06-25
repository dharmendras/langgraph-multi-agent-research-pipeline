# ADR-003: State Schema Design — TypedDict Over Dict or Pydantic BaseModel

**Status:** Accepted
**Date:** 2025-01-11
**Author:** Dharmendra Singh Baghel

---

## Context

LangGraph's StateGraph requires a state schema. Three options were evaluated:

1. Raw `dict` — Python's native untyped dictionary
2. `TypedDict` — typed dictionary with IDE and type-checker support
3. `Pydantic BaseModel` — full validation, serialisation, and schema generation

---

## Options Evaluated

### Option 1: Raw dict

```python
state = {"topic": "...", "findings": [...]}
```

**Pros:** Zero overhead; no imports; completely flexible
**Cons:** No type safety; a typo in a field name (`"finding"` vs `"findings"`) fails silently
at runtime; IDE provides no autocomplete; impossible to statically verify which fields an agent
reads or writes

In production agentic systems, silent wrong-key reads are one of the hardest bugs to find.
An agent that reads from `state["finding"]` instead of `state["findings"]` returns None
rather than raising — the downstream agent sees an empty list rather than an error, and
the system appears to work while producing wrong outputs.

### Option 2: TypedDict (chosen)

```python
class ResearchState(TypedDict):
    topic: str
    findings: list[dict]
```

**Pros:** Full type-checker support (mypy, pyright, Pylance); IDE autocomplete; LangGraph
native — no conversion overhead; supports `Required` and `NotRequired` for optional fields
**Cons:** No runtime validation; TypedDict is a type hint, not a runtime check; partial
updates require returning a dict with only the changed fields (which LangGraph handles)

### Option 3: Pydantic BaseModel

```python
class ResearchState(BaseModel):
    topic: str
    findings: list[dict] = []
```

**Pros:** Runtime validation on every assignment; automatic JSON schema generation;
`.model_dump()` for serialisation
**Cons:** LangGraph expects TypedDict for its state reducers; using Pydantic BaseModel
requires custom reducer configuration; adds serialisation/deserialisation overhead at every
state transition; Pydantic v2 has changed several APIs and version pinning is critical

---

## Decision

**TypedDict.**

LangGraph's native state type is TypedDict. Using it without conversion means zero overhead
at state transitions. The type-checker support is sufficient for our purposes: mypy and
Pylance will catch field name typos and type mismatches at development time, which is where
we want to catch them.

Pydantic validation would be valuable if state were crossing API boundaries (user input,
external services). But state only moves between agents in the same process — the agents
themselves are responsible for validating their inputs. Adding Pydantic validation at the
state level would add overhead without adding safety, because the TypedDict already prevents
the most common error (wrong field names) at the type-checker level.

---

## Consequences

**Positive:**
- Zero conversion overhead between state transitions
- Full IDE support in editors that use Pylance or similar LSP
- All state fields are declared upfront — the schema is self-documenting
- State can be serialised with `json.dumps(dict(state))` without any adapter

**Negative:**
- All state fields must be declared upfront — adding a field later requires a schema change
  (this is actually a feature: it forces explicit API contract evolution)
- TypedDict does not validate at runtime — a malformed state dict will not raise during
  execution, only during type checking

**Treating the constraint as a feature:**
The requirement to declare all state fields upfront is a forcing function for good API
design. If an agent needs a new field, it must update the schema and AGENT_CONTRACTS.md.
This creates a visible record of every state change in the git history.
