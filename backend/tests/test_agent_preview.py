"""Offline tests for the animated project preview: no network, no API key."""

import base64
import io
import random
from types import SimpleNamespace

import pytest
from PIL import Image

from showroom.agent import preview as preview_module
from showroom.agent.preview import (
    MAX_GIF_BYTES,
    MAX_PNG_BYTES,
    SIZE,
    Preview,
    main,
    make_preview,
    procedural_preview,
)
from showroom.config import REPO_ROOT


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    """Keep a real API key and model choice from the environment out of every test.

    :param monkeypatch: pytest fixture that restores the environment afterwards.
    """
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_IMAGE_MODEL", raising=False)


class ProviderError(Exception):
    """Error with an HTTP status, like the errors of the OpenAI SDK.

    :param message: Error text, which must never reach the log.
    :param status_code: HTTP status.
    """

    def __init__(self, message: str, status_code: int) -> None:
        """Store the status (parameters: see the class)."""
        super().__init__(message)
        self.status_code = status_code


class FakeImages:
    """Stands in for ``client.images`` of the OpenAI SDK and records every call.

    :param answers: One answer per call, the last one repeats: image bytes to return as
        ``b64_json``, or an exception to raise.
    """

    def __init__(self, *answers: bytes | Exception) -> None:
        """Store the answers (parameters: see the class)."""
        self.answers = answers
        self.calls: list[dict] = []

    def generate(self, **params) -> SimpleNamespace:
        """Record the call, then raise or answer like ``ImagesResponse``.

        :param params: Keyword arguments of the SDK call.
        :returns: Object with ``data[0].b64_json``.
        """
        self.calls.append(params)
        answer = self.answers[min(len(self.calls), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        image = SimpleNamespace(b64_json=base64.b64encode(answer).decode())
        return SimpleNamespace(data=[image])


def fake_client(*answers: bytes | Exception) -> SimpleNamespace:
    """Return an object with ``images.generate``, like ``openai.OpenAI``.

    :param answers: See :class:`FakeImages`.
    :returns: The fake client.
    """
    return SimpleNamespace(images=FakeImages(*answers))


def noise_image(side: int, frames: int = 1) -> bytes:
    """Random pixels, the worst case for compression: a PNG, or a GIF if ``frames`` > 1.

    :param side: Width and height in px.
    :param frames: Number of frames.
    :returns: The encoded image.
    """
    rng = random.Random(7)
    images = [
        Image.frombytes("RGB", (side, side), rng.randbytes(side * side * 3)) for _ in range(frames)
    ]
    buffer = io.BytesIO()
    if frames > 1:
        images[0].save(buffer, "GIF", save_all=True, append_images=images[1:])
    else:
        images[0].save(buffer, "PNG")
    return buffer.getvalue()


def assert_valid(preview: Preview) -> Image.Image:
    """Check formats, sizes and byte limits of a preview.

    :param preview: Preview to check.
    :returns: The opened GIF.
    """
    gif = Image.open(io.BytesIO(preview.gif))
    png = Image.open(io.BytesIO(preview.png))
    assert (gif.format, gif.size, png.format, png.size) == (
        "GIF",
        (SIZE, SIZE),
        "PNG",
        (SIZE, SIZE),
    )
    assert gif.n_frames > 1
    assert gif.convert("RGBA").getpixel((0, 0))[3] == 0  # transparent outside the planet
    assert len(preview.gif) <= MAX_GIF_BYTES
    assert len(preview.png) <= MAX_PNG_BYTES
    return gif


def test_procedural_preview_is_the_same_for_the_same_id():
    """Without a key and a client, the planet depends on the id and topic only."""
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", "Finance")
    assert preview.source == "procedural"
    assert_valid(preview)
    assert make_preview("invoice-ai", "Renamed", "Other text.", "Finance") == preview
    assert procedural_preview("meeting-notes", "Finance").gif != preview.gif


def test_accent_sets_the_planet_colour():
    """The accent that the map shows for the planet colours the preview (here: its glow)."""
    preview = procedural_preview("invoice-ai", "Finance", accent="#a78bfa")
    png = Image.open(io.BytesIO(preview.png)).convert("RGBA")
    red, green, blue, alpha = png.getpixel((SIZE // 2 + 66, SIZE // 2))
    assert alpha > 0
    # Resizing the half-transparent glow rounds each channel by a few units.
    assert max(abs(red - 167), abs(green - 139), abs(blue - 250)) <= 6


def test_ai_still_is_animated():
    """A still from the image model is animated; the request asks for an animated GIF first."""
    client = fake_client(noise_image(816))
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "ai"
    assert_valid(preview)
    (call,) = client.images.calls
    assert (call["model"], call["output_format"]) == ("gpt-image-2.6-flare", "gif")
    assert "Invoice AI: Extracts line items." in call["prompt"]
    assert "no text" in call["prompt"]


def test_ai_gif_frames_are_kept():
    """An animated GIF from the image model is resized and keeps its frames."""
    client = fake_client(noise_image(256, frames=6))
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "ai"
    assert assert_valid(preview).n_frames == 6


def test_ai_gif_frames_are_capped():
    """A GIF with many frames is cut to the API maximum and stays within the byte limit."""
    client = fake_client(noise_image(64, frames=96))
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "ai"
    assert assert_valid(preview).n_frames <= 16


@pytest.mark.parametrize("limit", ["_MAX_AI_BYTES", "_MAX_AI_PIXELS", "MAX_GIF_BYTES"])
def test_ai_output_over_a_limit_falls_back(monkeypatch, limit):
    """Payload, pixel count or encoded GIF over its limit: the procedural planet is used."""
    monkeypatch.setattr(preview_module, limit, 1000)
    client = fake_client(noise_image(256))
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "procedural"


def test_static_ai_image_falls_back():
    """A plain still gives identical zoom frames; a static GIF is replaced by the planet."""
    buffer = io.BytesIO()
    Image.new("RGB", (816, 816), (40, 90, 160)).save(buffer, "PNG")
    client = fake_client(buffer.getvalue())
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "procedural"
    assert_valid(preview)


def test_ambient_key_needs_an_opt_in(monkeypatch):
    """A key that is set for the chat alone never starts a paid image call."""
    monkeypatch.setenv("OPENAI_API_KEY", "sk-chat-only")
    clients = []

    def make_client(**options):
        clients.append(options)
        return fake_client(noise_image(256))

    monkeypatch.setattr(preview_module, "OpenAI", make_client)
    plain = make_preview("invoice-ai", "Invoice AI", "Extracts line items.")
    assert (plain.source, clients) == ("procedural", [])
    opted_in = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", use_ai=True)
    assert (opted_in.source, len(clients)) == ("ai", 1)


def test_ai_error_falls_back_to_procedural(caplog):
    """A failed request falls back without a second call; the log has no provider text."""
    client = fake_client(ProviderError("quota exceeded for key sk-secret", 429))
    preview = make_preview(
        "invoice-ai", "Invoice AI", "Extracts line items.", "Finance", image_client=client
    )
    assert preview == procedural_preview("invoice-ai", "Finance")
    assert [call["output_format"] for call in client.images.calls] == ["gif"]
    assert "ProviderError" in caplog.text and "429" in caplog.text
    assert "sk-secret" not in caplog.text and "quota" not in caplog.text


def test_rejected_gif_request_retries_with_a_still(caplog):
    """If the provider rejects GIF output (HTTP 400 or 403), one still is asked for."""
    client = fake_client(ProviderError("gif is not available for sk-secret", 403), noise_image(816))
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "ai"
    assert [call["output_format"] for call in client.images.calls] == ["gif", "png"]
    assert "sk-secret" not in caplog.text


def test_cli_writes_gif_and_png(tmp_path):
    """The CLI reads showroom.yaml and writes <id>.gif and <id>.png in the given accent."""
    folder = REPO_ROOT / "prototypes" / "meeting-notes"
    main([str(folder), "--out", str(tmp_path), "--accent", "#38bdf8"])
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "meeting-notes.gif",
        "meeting-notes.png",
    ]
    expected = procedural_preview("meeting-notes", "Productivity", accent="#38bdf8")
    assert (tmp_path / "meeting-notes.gif").read_bytes() == expected.gif
