# ADR-004: LLM Selection — Groq LLaMA 3 70B for POC

**Status:** Accepted (POC only — see Production Path below)
**Date:** 2025-01-11
**Author:** Dharmendra Singh Baghel

---

## Context

The pipeline makes LLM calls in two agents: AnalystAgent (insight extraction,
contradiction identification) and WriterAgent (report composition). We need an LLM that:

- Is accessible without payment for development and demonstration
- Is capable enough to produce coherent analysis and professional writing at 70B scale
- Can be swapped for a production-grade model with minimal code changes

---

## Options Evaluated

| Provider | Model | Cost | Quality | Latency | Key Risk |
|---|---|---|---|---|---|
| **Groq** | LLaMA 3 70B | Free tier | Good | Very fast (500 tokens/s) | Rate limits on free tier |
| **OpenAI** | GPT-4o | $2.50/1M input | Excellent | Moderate | Cost at scale |
| **Anthropic** | Claude Sonnet | $3.00/1M input | Excellent | Moderate | Cost at scale |
| **Ollama (local)** | LLaMA 3 70B | Free | Good | Slow (hardware-dependent) | Requires 40GB+ VRAM |
| **Together AI** | LLaMA 3 70B | $0.90/1M input | Good | Fast | Cost at scale |

---

## Decision

**Groq LLaMA 3 70B for the POC.**

The primary reason: Groq provides free API access to LLaMA 3 70B, which is sufficient
for the analytical and writing tasks in this pipeline. A developer can clone this repo,
add their free Groq API key, and run the full pipeline without any payment.

Groq's LPU (Language Processing Unit) architecture delivers inference at ~500 tokens per
second — significantly faster than GPU-based inference. For a pipeline that makes 3–5 LLM
calls per research task, this means end-to-end latency of 5–10 seconds rather than 30–60.

LLaMA 3 70B quality is appropriate for the POC use case. For tasks requiring fine-grained
analytical judgment (detecting subtle contradictions between sources, writing nuanced
executive summaries), GPT-4o or Claude Sonnet would produce noticeably better outputs.
This is a known limitation of the POC.

---

## Abstraction Design

The GroqLLMClient class in `app/llm/groq_client.py` is the only file that knows which
LLM provider is being used. It presents a stable interface:

```python
def generate(system_prompt: str, user_prompt: str) -> dict
def generate_structured(system_prompt: str, user_prompt: str, output_format: str) -> str
```

Swapping to OpenAI GPT-4o requires:

```python
# Before (groq_client.py):
from langchain_groq import ChatGroq
self._llm = ChatGroq(api_key=..., model="llama3-70b-8192")

# After (openai_client.py):
from langchain_openai import ChatOpenAI
self._llm = ChatOpenAI(api_key=..., model="gpt-4o")
```

The rest of the codebase does not change. This abstraction is the single most important
architectural decision in the LLM layer — it ensures the POC can evolve to production
without a codebase rewrite.

---

## Production Path

Replace `GroqLLMClient` with:

- **Primary:** `ChatOpenAI` (GPT-4o) or `ChatAnthropic` (Claude Sonnet 4.x) — superior
  analytical quality for complex research tasks
- **Fallback:** Groq remains useful as a fast, low-cost option for lower-stakes sub-tasks
  (e.g., contradiction checking, metadata extraction) while reserving GPT-4o for report
  composition
- **Cost control:** Implement the token budget pattern from docs/PRODUCTION_NOTES.md

---

## Consequences

**Positive:**
- Zero cost for development and demonstration
- Fast inference reduces feedback loop during development
- Single-file LLM abstraction means production upgrade is a one-file change

**Negative:**
- Free tier rate limits (6,000 RPM on LLaMA 3 70B as of 2025) may constrain
  parallel testing or high-volume demos
- LLaMA 3 70B produces lower-quality analytical writing than frontier models —
  reports may require more editing in production use
- Groq does not currently support fine-tuning; a domain-specific analyst agent
  would require moving to a provider that supports fine-tuning
