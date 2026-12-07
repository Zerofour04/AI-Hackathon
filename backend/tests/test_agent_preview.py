"""Offline tests for the animated project preview: no network, no API key."""

import base64
import io
import random
from types import SimpleNamespace

import pytest
from PIL import Image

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


class FakeImages:
    """Stands in for ``client.images`` of the OpenAI SDK and records every call.

    :param answer: Image bytes to return as ``b64_json``, or an exception to raise.
    """

    def __init__(self, answer: bytes | Exception) -> None:
        """Store the answer (parameters: see the class)."""
        self.answer = answer
        self.calls: list[dict] = []

    def generate(self, **params) -> SimpleNamespace:
        """Record the call, then raise or answer like ``ImagesResponse``.

        :param params: Keyword arguments of the SDK call.
        :returns: Object with ``data[0].b64_json``.
        """
        self.calls.append(params)
        if isinstance(self.answer, Exception):
            raise self.answer
        image = SimpleNamespace(b64_json=base64.b64encode(self.answer).decode())
        return SimpleNamespace(data=[image])


def fake_client(answer: bytes | Exception) -> SimpleNamespace:
    """Return an object with ``images.generate``, like ``openai.OpenAI``.

    :param answer: See :class:`FakeImages`.
    :returns: The fake client.
    """
    return SimpleNamespace(images=FakeImages(answer))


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


def test_ai_error_falls_back_to_procedural(caplog):
    """If both image requests fail, the caller gets the procedural planet and a warning."""
    client = fake_client(RuntimeError("quota exceeded"))
    preview = make_preview(
        "invoice-ai", "Invoice AI", "Extracts line items.", "Finance", image_client=client
    )
    assert preview == procedural_preview("invoice-ai", "Finance")
    assert [call["output_format"] for call in client.images.calls] == ["gif", "png"]
    assert "quota exceeded" in caplog.text


def test_cli_writes_gif_and_png(tmp_path):
    """The CLI reads showroom.yaml and writes <id>.gif and <id>.png."""
    main([str(REPO_ROOT / "prototypes" / "meeting-notes"), "--out", str(tmp_path)])
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "meeting-notes.gif",
        "meeting-notes.png",
    ]
