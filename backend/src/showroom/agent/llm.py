"""LLM client of the agent: one streamed model reply with tool calling, behind a small protocol.

:class:`OpenAIClient` uses the OpenAI Responses API. The chat agent (``chat.run_agent``) depends
only on :class:`LLMClient`, so another provider needs only another client class.
"""

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any, Protocol

from openai import AsyncOpenAI
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from ..config import BACKEND_DIR

# OpenAI's recommended default for tool-calling agents (research report, read 2026-12-07).
DEFAULT_MODEL = "gpt-6.2-sol"

# Bounds of one model request; the SDK defaults are a 600 s timeout and 2 retries.
REQUEST_TIMEOUT = 30.0  # seconds
MAX_RETRIES = 1
MAX_OUTPUT_TOKENS = 8_000  # per reply, reasoning tokens included
ENV_FILE = BACKEND_DIR / ".env"  # the file that showroom.config.Settings reads too


class _KeySettings(BaseSettings):
    """Where :func:`openai_api_key` looks: the environment first, then :data:`ENV_FILE`."""

    model_config = SettingsConfigDict(extra="ignore", env_ignore_empty=True)

    openai_api_key: SecretStr | None = None


def openai_api_key() -> SecretStr | None:
    """Return ``OPENAI_API_KEY`` from the environment, else from ``backend/.env``, else None.

    ``AsyncOpenAI()`` reads only the environment, but the team keeps local settings in
    ``backend/.env``, as :class:`showroom.config.Settings` does. A :class:`~pydantic.SecretStr`
    shows only asterisks in logs and reprs.
    """
    return _KeySettings(_env_file=ENV_FILE).openai_api_key


@dataclass(frozen=True)
class ToolCall:
    """A function call that the model requested.

    :param id: Call ID; the tool result refers to it.
    :param name: Tool name.
    :param arguments: Arguments as the JSON text that the model wrote.
    """

    id: str
    name: str
    arguments: str


class LLMClient(Protocol):
    """A chat model that streams text and requests tool calls."""

    def stream(
        self, transcript: list[Any], tools: list[dict], *, allow_tools: bool = True
    ) -> AsyncIterator[str | ToolCall]:
        """Stream one model reply: text deltas as ``str``, and the tool calls that it requests.

        :param transcript: The conversation: ``{"role", "content"}`` messages, then the items that
            this client and :meth:`tool_result` added. The client appends the reply's own items.
        :param tools: Tool specs ``{"name", "description", "parameters"}`` (JSON schema).
        :param allow_tools: ``False`` asks for a text-only reply.
        """
        ...

    def tool_result(self, call: ToolCall, output: str) -> Any:
        """Return the transcript item that gives the model the result of a tool call.

        :param call: The call.
        :param output: Result text for the model.
        """
        ...


class OpenAIClient:
    """:class:`LLMClient` on the OpenAI Responses API.

    :param model: Model ID; default: env ``OPENAI_CHAT_MODEL``, else :data:`DEFAULT_MODEL`.
    :param client: SDK client; default ``AsyncOpenAI`` with :data:`REQUEST_TIMEOUT`,
        :data:`MAX_RETRIES` and the key of :func:`openai_api_key`.
    :param max_output_tokens: Cap of each reply, reasoning tokens included.
    :raises openai.OpenAIError: If no client is given and no key is found.
    """

    def __init__(
        self,
        model: str | None = None,
        client: AsyncOpenAI | None = None,
        max_output_tokens: int = MAX_OUTPUT_TOKENS,
    ) -> None:
        """Pick the model and create the SDK client (parameters: see the class)."""
        self.model = model or os.environ.get("OPENAI_CHAT_MODEL") or DEFAULT_MODEL
        self.max_output_tokens = max_output_tokens
        if client is None:
            key = openai_api_key()
            client = AsyncOpenAI(
                api_key=key.get_secret_value() if key else None,
                timeout=REQUEST_TIMEOUT,
                max_retries=MAX_RETRIES,
            )
        self._client = client

    async def stream(
        self, transcript: list[Any], tools: list[dict], *, allow_tools: bool = True
    ) -> AsyncIterator[str | ToolCall]:
        """Stream one reply (see :meth:`LLMClient.stream`).

        The reply's output items (reasoning, message, function calls) go back into
        ``transcript`` unchanged, so the next round keeps the model's reasoning state.

        :raises RuntimeError: If the API reports a failed or incomplete response, or a stream
            error.
        :raises openai.OpenAIError: If the request fails.
        """
        events = await self._client.responses.create(
            model=self.model,
            input=transcript,
            tools=[{"type": "function", "strict": True, **spec} for spec in tools],
            tool_choice="auto" if allow_tools else "none",
            max_output_tokens=self.max_output_tokens,
            stream=True,
        )
        async with events:  # also closes the HTTP stream when the deadline cancels it
            async for event in events:
                if event.type == "response.output_text.delta":
                    yield event.delta
                elif event.type == "response.completed":
                    transcript.extend(event.response.output)
                    for item in event.response.output:
                        if item.type == "function_call":
                            yield ToolCall(
                                id=item.call_id, name=item.name, arguments=item.arguments
                            )
                elif event.type == "response.incomplete":  # its tool calls may be cut: run none
                    details = event.response.incomplete_details
                    reason = details.reason if details else "no reason given"
                    raise RuntimeError(f"OpenAI response incomplete: {reason}")
                elif event.type == "response.failed":
                    error = event.response.error
                    raise RuntimeError(
                        f"OpenAI response failed: {error.message if error else event}"
                    )
                elif event.type == "error":
                    raise RuntimeError(f"OpenAI stream error: {event.message}")

    def tool_result(self, call: ToolCall, output: str) -> dict:
        """Return a ``function_call_output`` item (see :meth:`LLMClient.tool_result`)."""
        return {"type": "function_call_output", "call_id": call.id, "output": output}
