"""Text embeddings for the visitor memory.

:class:`Embedder` is what :class:`showroom.agent.memory.VisitorMemory` needs;
:class:`OpenAIEmbedder` implements it with one plain HTTP request per text.
"""

import os
import sys
from typing import Protocol

import httpx


class Embedder(Protocol):
    """Turns text into a vector of fixed length.

    :ivar dimension: Length of every vector that :meth:`embed` returns.
    """

    dimension: int

    def embed(self, text: str) -> list[float]:
        """Embed one text.

        :param text: Text to embed.
        :returns: Vector of :attr:`dimension` floats.
        """
        ...


class OpenAIEmbedder:
    """:class:`Embedder` on the OpenAI embeddings API (``POST {base_url}/embeddings``).

    :param api_key: OpenAI API key; defaults to the ``OPENAI_API_KEY`` environment variable.
    :param model: Embedding model.
    :param dimension: Vector length, sent as ``dimensions`` (e.g. 256 or 1536).
    :param base_url: API base URL.
    :param timeout: Request timeout in seconds.
    :param transport: httpx transport; tests pass an :class:`httpx.MockTransport`.
    :raises ValueError: If no API key is given or set.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        model: str = "text-embedding-3-small",
        dimension: int = 256,
        base_url: str = "https://api.openai.com/v1",
        timeout: float = 15.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        """Check the API key and open the HTTP client (parameters: see the class)."""
        key = api_key or os.environ.get("OPENAI_API_KEY", "")
        if not key.strip():
            raise ValueError("OpenAI API key missing: pass api_key or set OPENAI_API_KEY")
        self.model = model
        self.dimension = dimension
        self._client = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {key}"},
            timeout=timeout,
            transport=transport,
        )

    def embed(self, text: str) -> list[float]:
        """Embed one text with one API request.

        :param text: Text to embed.
        :returns: Vector of :attr:`dimension` floats.
        :raises httpx.HTTPStatusError: If the API answers with a non-2xx status.
        :raises ValueError: If the answer holds no list of :attr:`dimension` finite numbers.
        """
        response = self._client.post(
            "/embeddings", json={"model": self.model, "input": text, "dimensions": self.dimension}
        )
        response.raise_for_status()
        try:
            raw = response.json()["data"][0]["embedding"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise ValueError(f"malformed embeddings response: {exc!r}") from exc
        if not isinstance(raw, list) or len(raw) != self.dimension:
            raise ValueError(
                f"malformed embeddings response: expected a list of {self.dimension} numbers"
            )
        if not all(map(_is_finite_number, raw)):
            raise ValueError("malformed embeddings response: a value is not a finite number")
        return [float(x) for x in raw]


def _is_finite_number(value: object) -> bool:
    """Tell whether a parsed JSON value is a number that converts to a finite float.

    :param value: Parsed JSON value.
    :returns: ``False`` for strings such as ``"NaN"``, for ``bool`` (an ``int`` subclass),
        for NaN and infinities, and for integers too large for a float.
    """
    if isinstance(value, bool) or not isinstance(value, int | float):
        return False
    # The comparison is exact for ints; math.isfinite() raises OverflowError for a huge int.
    return abs(value) <= sys.float_info.max
