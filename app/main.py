"""FastAPI application entry point for the Multi-Agent Orchestration Framework."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import research, status, trace
from app.orchestrator.runner import OrchestratorRunner

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialise shared resources on startup, clean up on shutdown."""
    logger.info("=" * 60)
    logger.info("Multi-Agent Orchestration Framework starting up")
    logger.info("Agents: ResearcherAgent → AnalystAgent → WriterAgent")
    logger.info("=" * 60)

    app.state.runner = OrchestratorRunner()
    logger.info("OrchestratorRunner ready — API is live")

    yield

    logger.info("Multi-Agent Orchestration Framework shutting down")


app = FastAPI(
    title="Multi-Agent Orchestration Framework",
    description=(
        "Enterprise research pipeline powered by three collaborative AI agents: "
        "ResearcherAgent (web search), AnalystAgent (scoring + insights), "
        "WriterAgent (structured report generation). "
        "Built with LangGraph + Groq LLaMA 3 70B."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

# CORS — allow all origins for POC; restrict in production
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount API routers
app.include_router(research.router, prefix="/api/v1", tags=["Research"])
app.include_router(trace.router, prefix="/api/v1", tags=["Observability"])
app.include_router(status.router, prefix="/api/v1", tags=["Observability"])


@app.get("/health", tags=["Health"])
def health_check() -> dict:
    """Return service health status and registered agent names."""
    return {
        "status": "ok",
        "version": "1.0.0",
        "agents": ["researcher", "analyst", "writer"],
        "framework": "LangGraph",
        "llm": "Groq LLaMA 3 70B",
    }
