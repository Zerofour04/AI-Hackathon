"""Offline tests for the agent's embedder and Semvec visitor memory."""

import json

import httpx
import pytest

from showroom.agent.embeddings import OpenAIEmbedder


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Keep real API and signing keys from the environment out of every test."""
    for name in (
        "OPENAI_API_KEY",
        "SEMVEC_COMPLIANCE_PRIVKEY_PEM",
        "SEMVEC_COMPLIANCE_PRIVKEY_FILE",
    ):
        monkeypatch.delenv(name, raising=False)


def mock_embedder(handler, **kwargs) -> OpenAIEmbedder:
    """Return an :class:`OpenAIEmbedder` whose requests go to ``handler`` instead of the network.

    :param handler: Function from :class:`httpx.Request` to :class:`httpx.Response`.
    :param kwargs: Constructor arguments.
    :returns: The embedder.
    """
    return OpenAIEmbedder(transport=httpx.MockTransport(handler), **kwargs)


def test_openai_embedder_request_and_vector(monkeypatch):
    """The request follows the OpenAI embeddings API; the key comes from OPENAI_API_KEY."""
    monkeypatch.setenv("OPENAI_API_KEY", "env-test-key")
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"data": [{"embedding": [0.5, -1, 0]}]})

    assert mock_embedder(handler, dimension=3).embed("Does it work with SAP?") == [0.5, -1.0, 0.0]
    (request,) = requests
    assert str(request.url) == "https://api.openai.com/v1/embeddings"
    assert request.headers["Authorization"] == "Bearer env-test-key"
    body = {"model": "text-embedding-3-small", "input": "Does it work with SAP?", "dimensions": 3}
    assert json.loads(request.content) == body


@pytest.mark.parametrize("api_key", [None, "", "  "])
def test_openai_embedder_requires_api_key(api_key):
    """Without a usable key the constructor fails before any request."""
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        OpenAIEmbedder(api_key)


@pytest.mark.parametrize("status", [401, 500])
def test_openai_embedder_raises_on_http_error(status):
    """A non-2xx answer raises instead of returning a vector."""
    embedder = mock_embedder(lambda request: httpx.Response(status, json={}), api_key="test-key")
    with pytest.raises(httpx.HTTPStatusError):
        embedder.embed("hello")


@pytest.mark.parametrize("body", [{"data": []}, {"data": [{"embedding": [1.0, 2.0]}]}])
def test_openai_embedder_rejects_malformed_response(body):
    """A 2xx answer without a vector of the requested length raises ValueError."""
    embedder = mock_embedder(lambda r: httpx.Response(200, json=body), api_key="k", dimension=3)
    with pytest.raises(ValueError, match="malformed"):
        embedder.embed("hello")
