"""Offline tests for the animated project preview: no network, no API key."""

import base64
import io
import os
import random
import stat
import struct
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


def growing_gif(small: int, large: int) -> bytes:
    """GIF with a small x small px screen whose second frame is large x large px.

    Pillow grows the canvas only when it seeks to the second frame. Each pixel is written as a
    clear code plus a literal, so the LZW codes stay 3 bits wide.

    :param small: Side of the screen and of the first frame (black).
    :param large: Side of the second frame (white).
    :returns: The GIF bytes.
    """

    def frame(side: int, color: int) -> bytes:
        codes = [4, color] * (side * side) + [5]  # 4: clear, 5: end of information
        bits = sum(code << (3 * i) for i, code in enumerate(codes))
        data = bits.to_bytes((3 * len(codes) + 7) // 8, "little")
        blocks = b"".join(
            bytes([len(data[i : i + 255])]) + data[i : i + 255] for i in range(0, len(data), 255)
        )
        descriptor = b"\x2c" + struct.pack("<4HB", 0, 0, side, side, 0)
        return descriptor + b"\x02" + blocks + b"\x00"  # LZW minimum code size 2

    screen = struct.pack("<2H3B", small, small, 0x80, 0, 0) + bytes([0, 0, 0, 255, 255, 255])
    return b"GIF89a" + screen + frame(small, 0) + frame(large, 1) + b"\x3b"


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


def write_manifest(folder, prototype_id: str) -> None:
    """Write the showroom.yaml fields that the CLI reads into a new prototype folder.

    :param folder: Folder to create.
    :param prototype_id: Prototype id.
    """
    folder.mkdir()
    (folder / "showroom.yaml").write_text(f"id: {prototype_id}\nname: Demo\none_liner: A test.\n")


@pytest.fixture
def stub_render(monkeypatch):
    """Replace the renderer in CLI tests that check files, not pictures.

    :param monkeypatch: pytest fixture that restores the module afterwards.
    """
    fake = Preview(gif=b"GIF89a", png=b"PNG", source="procedural")
    monkeypatch.setattr(preview_module, "make_preview", lambda *args, **kwargs: fake)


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


def test_ai_gif_frame_that_grows_the_canvas_falls_back(monkeypatch, caplog):
    """A later frame over the pixel cap is rejected before it is decoded."""
    monkeypatch.setattr(preview_module, "_MAX_AI_PIXELS", 1000)
    client = fake_client(growing_gif(16, 64))
    preview = make_preview("invoice-ai", "Invoice AI", "Extracts line items.", image_client=client)
    assert preview.source == "procedural"
    assert "64 x 64 px" in caplog.text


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
    assert main([str(folder), "--out", str(tmp_path), "--accent", "#38bdf8"]) == 0
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "meeting-notes.gif",
        "meeting-notes.png",
    ]
    expected = procedural_preview("meeting-notes", "Productivity", accent="#38bdf8")
    assert (tmp_path / "meeting-notes.gif").read_bytes() == expected.gif


def test_cli_continues_after_a_bad_folder(tmp_path, capsys, stub_render):
    """A folder without a manifest is reported; the other folders are still written."""
    write_manifest(tmp_path / "one", "one")
    write_manifest(tmp_path / "two", "two")
    folders = [str(tmp_path / name) for name in ("one", "missing", "two")]
    assert main([*folders, "--out", str(tmp_path / "out")]) == 1
    written = sorted(path.name for path in (tmp_path / "out").iterdir())
    assert written == ["one.gif", "one.png", "two.gif", "two.png"]
    assert "missing" in capsys.readouterr().err


def test_cli_replaces_a_symlink_instead_of_following_it(tmp_path, stub_render):
    """An existing symlink in --out is replaced; the file it points to stays unchanged."""
    write_manifest(tmp_path / "one", "one")
    (tmp_path / "out").mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("keep")
    (tmp_path / "out" / "one.gif").symlink_to(outside)
    assert main([str(tmp_path / "one"), "--out", str(tmp_path / "out")]) == 0
    assert outside.read_text() == "keep"
    assert not (tmp_path / "out" / "one.gif").is_symlink()
    assert (tmp_path / "out" / "one.gif").read_bytes() == b"GIF89a"


def test_cli_reads_only_small_regular_manifests(tmp_path, monkeypatch, capsys, stub_render):
    """A symlinked manifest and one over the byte cap are rejected before parsing."""
    write_manifest(tmp_path / "real", "real")
    (tmp_path / "linked").mkdir()
    (tmp_path / "linked" / "showroom.yaml").symlink_to(tmp_path / "real" / "showroom.yaml")
    assert main([str(tmp_path / "linked"), "--out", str(tmp_path / "out")]) == 1
    assert "showroom.yaml is a symlink" in capsys.readouterr().err
    monkeypatch.setattr(preview_module, "_MAX_MANIFEST_BYTES", 10)
    assert main([str(tmp_path / "real"), "--out", str(tmp_path / "out")]) == 1
    assert "larger than 10 bytes" in capsys.readouterr().err
    assert not any((tmp_path / "out").iterdir())


def test_cli_rejects_a_symlinked_folder(tmp_path, capsys, stub_render):
    """A folder that is a symlink, e.g. to another checkout, is not read."""
    write_manifest(tmp_path / "real", "real")
    (tmp_path / "linked").symlink_to(tmp_path / "real", target_is_directory=True)
    assert main([str(tmp_path / "linked"), "--out", str(tmp_path / "out")]) == 1
    assert "the folder is a symlink" in capsys.readouterr().err
    assert not any((tmp_path / "out").iterdir())


@pytest.mark.parametrize("value", ["2026-02-30", "[" * 5000 + "]" * 5000])
def test_cli_continues_after_a_yaml_error(tmp_path, capsys, stub_render, value):
    """An invalid date (ValueError) or deep nesting (RecursionError) is reported per folder."""
    write_manifest(tmp_path / "bad", "bad")
    with (tmp_path / "bad" / "showroom.yaml").open("a") as manifest:
        manifest.write(f"extra: {value}\n")
    write_manifest(tmp_path / "good", "good")
    folders = [str(tmp_path / "bad"), str(tmp_path / "good")]
    assert main([*folders, "--out", str(tmp_path / "out")]) == 1
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["good.gif", "good.png"]
    assert "showroom.yaml is not valid YAML" in capsys.readouterr().err


def test_cli_keeps_a_private_umask(tmp_path, stub_render):
    """The outputs keep mkstemp's owner-only mode, so a private umask is never widened."""
    write_manifest(tmp_path / "one", "one")
    old_umask = os.umask(0o077)
    try:
        assert main([str(tmp_path / "one"), "--out", str(tmp_path / "out")]) == 0
    finally:
        os.umask(old_umask)
    modes = {path.name: stat.S_IMODE(path.stat().st_mode) for path in (tmp_path / "out").iterdir()}
    assert modes == {"one.gif": 0o600, "one.png": 0o600}
