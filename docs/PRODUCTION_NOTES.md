# Production Notes

What changes between this POC and a production deployment.
Everything here is a known limitation of the POC, not an oversight.

---

## 1. Replace DuckDuckGo with a Reliable Search API

DuckDuckGo's unofficial API is suitable for local development and demos. In production,
it should be replaced with one of:

- **Tavily** (`langchain_community.tools.TavilySearchResults`) — designed for AI agents,
  returns structured results with relevance scores, $0.01/search
- **SerpAPI** — comprehensive Google results, supports news, academic, image search
- **Bing Search API** — Microsoft Azure integration, enterprise SLA, volume pricing

The swap requires only changing `app/tools/search_tool.py`. No other file changes.
Both Tavily and SerpAPI return the same `{title, url, snippet}` structure this system expects.

---

## 2. Async Agent Execution for Parallel Research

The current pipeline is fully synchronous. For topics requiring deep research, parallelising
the ResearcherAgent across multiple query variants significantly improves quality:

```python
async def run_parallel_research(topic: str, query_variants: list[str]):
    tasks = [researcher.run_async(variant) for variant in query_variants]
    results = await asyncio.gather(*tasks, return_exceptions=True)
    merged_findings = [f for r in results if not isinstance(r, Exception) for f in r]
    return merged_findings
```

LangGraph supports async nodes natively. Change the node functions from `def` to `async def`
and invoke with `await graph.ainvoke(initial_state)`.

---

## 3. LangSmith for Production Trace Management

The current JSONL trace files work well for single-instance deployments. For multi-instance
production deployments, LangSmith provides:

- Centralised trace storage with project-level organisation
- Trace comparison across runs (same topic, different model versions)
- Latency and token cost dashboards
- Feedback collection linked to specific trace events

Integration requires adding `LANGCHAIN_API_KEY` and `LANGCHAIN_TRACING_V2=true` to `.env`.
LangGraph automatically sends traces to LangSmith when these variables are set.

---

## 4. Human-in-the-Loop After AnalystAgent

For regulated use cases (financial services, legal, pharmaceutical), the pipeline should
pause after the AnalystAgent and await human approval before the WriterAgent runs.

LangGraph implements this via `interrupt_before`:

```python
graph.compile(interrupt_before=["writer"])
```

The graph pauses at the writer node. The API returns a `"pending_approval"` status.
A human reviewer calls `POST /api/v1/research/{task_id}/approve` which resumes the graph
from its persisted checkpoint. LangGraph's checkpointing (via SqliteSaver or RedisSaver)
persists the full state between the pause and the resume.

---

## 5. Secrets Management

Move `GROQ_API_KEY` out of `.env` files in production:

- **AWS Secrets Manager**: `boto3.client('secretsmanager').get_secret_value(SecretId='groq-api-key')`
- **HashiCorp Vault**: `hvac.Client().secrets.kv.v2.read_secret_version(path='groq')`
- **GCP Secret Manager**: `google.cloud.secretmanager.SecretManagerServiceClient()`

Update `app/config.py` to retrieve secrets from the secrets manager rather than from
environment variables. The `Settings` class can use a `@model_validator` to fetch secrets
during initialisation.

Never commit API keys to version control. Never pass them through CI/CD environment
variables that are visible in build logs.

---

## 6. Token Budget Enforcement Per Task

Add a `token_budget` field to `ResearchState` and track cumulative tokens consumed:

```python
token_budget: int          # maximum tokens for this task
tokens_consumed: int       # running total updated by each agent
```

The `GroqLLMClient.generate()` method already returns token counts. Each agent should
add the consumed tokens to `state["tokens_consumed"]` after each LLM call. A budget check
at the start of each agent's `run()` method aborts the agent if the budget is exhausted.

---

## 7. Rate Limiting on /research Endpoint

The `/research` endpoint can be slow (5–15 seconds). Without rate limiting, a single
misbehaving client can exhaust your Groq API quota. Add:

```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@router.post("/research")
@limiter.limit("10/minute")
def run_research(request: Request, body: ResearchRequest):
    ...
```

`slowapi` is a FastAPI-compatible rate limiting library. Configure limits per IP, per API
key, or per user depending on your authentication model.

---

## 8. Docker and Docker Compose

Dockerfile:

```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN mkdir -p traces reports
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
```

docker-compose.yml:

```yaml
version: "3.9"
services:
  api:
    build: .
    ports:
      - "8000:8000"
    env_file: .env
    volumes:
      - ./traces:/app/traces
      - ./reports:/app/reports
  redis:
    image: redis:7-alpine
    ports:
      - "6379:6379"
```

---

## 9. Redis Queue for Async Research Tasks

For long-running research tasks (15+ seconds), the synchronous API pattern breaks down.
The production pattern:

1. `POST /research` enqueues a task and returns `{task_id, status: "queued"}` immediately
2. A Celery/ARQ worker picks up the task, runs the pipeline, writes results to Redis
3. `GET /status/{task_id}` reads from Redis — no filesystem access needed
4. `GET /trace/{task_id}` reads the JSONL trace from persistent storage
5. Optionally: webhook callback on completion for push-based clients

This pattern handles traffic spikes gracefully: workers process at their own pace,
the API stays responsive, and no request times out due to LLM latency.

```python
# arq worker definition
async def run_research_task(ctx: dict, topic: str, task_id: str):
    runner = ctx["runner"]
    result = runner.run(topic)
    await ctx["redis"].setex(f"result:{task_id}", 3600, json.dumps(result))
```
