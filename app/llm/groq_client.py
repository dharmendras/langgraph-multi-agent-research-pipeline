"""Groq LLaMA 3 LLM client wrapper using LangChain's ChatGroq integration."""

import time

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.config import get_settings


class GroqLLMClient:
    """
    Thin wrapper around ChatGroq that provides a stable interface for agents.

    Agents call generate() or generate_structured() — never ChatGroq directly.
    This abstraction means swapping to OpenAI/Claude is a one-file change.
    """

    def __init__(self) -> None:
        """Initialise the ChatGroq client from application settings."""
        settings = get_settings()
        self.model = settings.groq_model
        self._llm = ChatGroq(
            api_key=settings.groq_api_key,
            model=self.model,
            temperature=0.1,
            max_retries=settings.max_agent_retries,
        )

    def generate(self, system_prompt: str, user_prompt: str) -> dict:
        """
        Send a system + user message pair to the LLM and return a result dict.

        Returns:
            {
                "content":    str   — raw text response,
                "model":      str   — model id used,
                "tokens":     int   — total tokens consumed,
                "latency_ms": float — wall-clock time in milliseconds,
            }
        """
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ]
        start = time.perf_counter()
        response = self._llm.invoke(messages)
        latency_ms = (time.perf_counter() - start) * 1000.0

        tokens = 0
        if hasattr(response, "usage_metadata") and response.usage_metadata:
            tokens = response.usage_metadata.get("total_tokens", 0)

        return {
            "content": response.content,
            "model": self.model,
            "tokens": tokens,
            "latency_ms": round(latency_ms, 2),
        }

    def generate_structured(
        self, system_prompt: str, user_prompt: str, output_format: str
    ) -> str:
        """
        Generate a response expected to conform to a specific output format.

        Appends a strict instruction to the system prompt so the model returns
        only the requested format with no preamble or conversational wrapper.

        Args:
            system_prompt: Base system context for the agent.
            user_prompt:   The specific task prompt.
            output_format: Description of the expected output structure
                           (e.g. "a numbered list", "JSON object").

        Returns:
            Raw string content from the model.
        """
        enhanced_system = (
            f"{system_prompt}\n\n"
            f"Output format required: {output_format}\n"
            "Respond ONLY in the format specified. No preamble. No explanation. "
            "No markdown code fences unless the format is explicitly markdown."
        )
        result = self.generate(enhanced_system, user_prompt)
        return result["content"]
