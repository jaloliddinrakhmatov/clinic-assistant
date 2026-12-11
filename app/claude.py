"""Answers from Claude through the official Anthropic SDK.

Used when ANTHROPIC_API_KEY is set; otherwise llm.py uses an OpenAI-compatible
API (Groq, Gemini, or a model on your own server with Ollama).
"""

import logging

import anthropic

from app.config import get_settings

log = logging.getLogger(__name__)


class ClaudeUnavailable(Exception):
    """Claude gave no usable answer; the caller falls back to the knowledge base."""


async def ask_claude(system_prompt: str, question: str) -> str:
    settings = get_settings()
    client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, timeout=settings.anthropic_timeout_seconds)
    try:
        response = await client.beta.messages.create(
            model=settings.anthropic_model,
            # Thinking counts toward this limit; the prompt itself asks for 3-5 sentences.
            max_tokens=16000,
            output_config={"effort": settings.anthropic_effort},
            system=system_prompt,
            messages=[{"role": "user", "content": question}],
            # If the model declines for policy reasons, the API retries on its default fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError as exc:
        raise ClaudeUnavailable("Anthropic API key is invalid (check ANTHROPIC_API_KEY)") from exc
    except anthropic.RateLimitError as exc:
        raise ClaudeUnavailable("Anthropic rate limit reached") from exc
    except anthropic.APIStatusError as exc:
        raise ClaudeUnavailable(f"Anthropic API error {exc.status_code}: {exc.message}") from exc
    except anthropic.APIConnectionError as exc:
        raise ClaudeUnavailable("Cannot reach the Anthropic API") from exc

    if response.stop_reason == "refusal":
        raise ClaudeUnavailable("Claude declined to answer")
    text = "".join(block.text for block in response.content if block.type == "text").strip()
    if not text:
        raise ClaudeUnavailable(f"Empty answer (stop_reason={response.stop_reason})")
    return text
