# Agent Contracts

This document defines the input/output contract for every agent in the pipeline.
An engineer can add a new agent or replace an existing one by reading this file alone.

---

## ResearcherAgent

### Input (reads from state)
| Field | Type | Expected value |
|---|---|---|
| `topic` | `str` | Non-empty research topic string, 5–200 chars |
| `task_id` | `str` | UUID string for the current task |

### Output (writes to state)
| Field | Type | Guarantee |
|---|---|---|
| `raw_search_results` | `list[dict]` | List of `{title, url, snippet}` dicts; may be empty if search fails |
| `extracted_findings` | `list[dict]` | List of `{url, title, sentences, source_index}` dicts; may be empty |
| `current_agent` | `str` | Always set to `"analyst"` (on success and failure) |
| `agent_trace` | `list[dict]` | At least 2 events appended: `researcher_started`, `researcher_complete` |
| `errors` | `list[dict]` | Any search or extraction errors recorded here; never raised |

### Side effects
- Makes HTTP requests to DuckDuckGo search API (no API key required)
- Reads `max_search_results` from application settings

### Failure behaviour
If search returns zero results: `extracted_findings` is `[]`, no error is added (this is not
an error condition), `current_agent` is still set to `"analyst"`.

If search raises an exception: error is added to `errors`, `extracted_findings` is `[]`,
agent completes normally. The conditional edge `check_researcher_output` will route to END
if `errors` is non-empty AND `extracted_findings` is empty.

---

## AnalystAgent

### Input (reads from state)
| Field | Type | Expected value |
|---|---|---|
| `extracted_findings` | `list[dict]` | Output from ResearcherAgent; may be empty |
| `topic` | `str` | Original research topic |
| `task_id` | `str` | UUID for logging |

### Output (writes to state)
| Field | Type | Guarantee |
|---|---|---|
| `scored_findings` | `list[dict]` | Every item from `extracted_findings` with added `reliability`, `relevance`, `combined` float fields |
| `filtered_findings` | `list[dict]` | Subset of `scored_findings` where `combined >= 0.40`; may be empty |
| `key_insights` | `list[str]` | List of insight strings, typically 5; may be shorter if findings are thin |
| `contradictions` | `list[str]` | List of contradiction strings; empty list (not null) if none found |
| `current_agent` | `str` | Always set to `"writer"` |
| `agent_trace` | `list[dict]` | At least 5 events appended (started, scoring, filtering, insights, contradictions, complete) |
| `errors` | `list[dict]` | Any LLM call failures recorded here |

### Side effects
- Makes LLM API calls to Groq (2 calls per run: one for insights, one for contradictions)
- Calls `Scorer.score()` once per finding (pure Python, no network)

### Failure behaviour
If `extracted_findings` is empty: `scored_findings`, `filtered_findings` are `[]`,
`key_insights` returns a single fallback message, `contradictions` is `[]`.
Agent completes without error.

If an LLM call fails: error recorded in `errors`, fallback value used (`[]` for insights/
contradictions), agent continues. The conditional edge `check_analyst_output` will route
to END if `filtered_findings` is empty regardless of error cause.

---

## WriterAgent

### Input (reads from state)
| Field | Type | Expected value |
|---|---|---|
| `filtered_findings` | `list[dict]` | Output from AnalystAgent; should be non-empty (conditional edge ensures this) |
| `key_insights` | `list[str]` | Extracted insights from AnalystAgent |
| `contradictions` | `list[str]` | Contradictions from AnalystAgent; may be empty list |
| `topic` | `str` | Original research topic |
| `task_id` | `str` | UUID for logging |

### Output (writes to state)
| Field | Type | Guarantee |
|---|---|---|
| `report_markdown` | `str` | Non-empty Markdown string; fallback report used if LLM fails |
| `report_metadata` | `dict` | Always contains `word_count`, `source_count`, `section_count`, `generated_at` |
| `status` | `str` | Always set to `"completed"` |
| `agent_trace` | `list[dict]` | At least 3 events appended: started, report_composed, complete |
| `errors` | `list[dict]` | Any LLM call failures recorded here |

### Side effects
- Makes 1 LLM API call to Groq for report composition

### Failure behaviour
If LLM call fails: `_fallback_report()` is called, which produces a minimal Markdown report
from state data without LLM assistance. Error recorded in `errors`. `status` is still set to
`"completed"` because a fallback report was produced. The API response will include the error
in its `errors` field so the caller can distinguish LLM-assisted vs fallback reports.

---

## Adding a New Agent

To add a fourth agent (e.g. a `ValidatorAgent` that checks report claims against sources):

1. Create `app/agents/validator_agent.py` inheriting from `BaseAgent`
2. Add the new output fields to `ResearchState` in `app/state/research_state.py`:
   ```python
   validation_results: list[dict]
   validation_score: float
   ```
3. Add a node in `app/orchestrator/graph.py`:
   ```python
   graph.add_node("validator", validator_node)
   ```
4. Add a conditional edge after the writer node
5. Add the agent's contract to this file
6. Write unit tests in `tests/test_agents.py`

The existing agents do not need to change because state fields owned by other agents
are never modified by the ValidatorAgent — only read.
