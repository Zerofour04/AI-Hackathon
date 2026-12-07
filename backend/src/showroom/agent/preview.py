"""Animated preview icons for prototypes: one small planet per project.

:func:`make_preview` returns an animated GIF (for an HTML ``<img>`` overlay) and a static PNG
(for a CSS animation), both :data:`SIZE` px square. By default it draws a procedural planet that
is the same for the same project id and colour. Only on an opt-in (``use_ai=True`` with a key,
or an injected client) does the paid image model draw a symbolic emblem; when anything in that
path fails or breaks a limit, the procedural planet is drawn instead. The look follows
``frontend/src/space/SpaceView.tsx``: the planet's accent colour, white highlight top left, dark
shadow bottom right, soft glow.

The harvester gives each draft without a preview the procedural planet (``agent/harvest.py``);
the sample prototypes ship generated GIFs.

CLI: ``python -m showroom.agent.preview <prototype_dir>... --out DIR [--accent #RRGGBB] [--ai]``
"""

import argparse
import base64
import errno
import hashlib
import io
import logging
import math
import os
import random
import re
import stat
import sys
import tempfile
from collections.abc import Callable, Sequence
from functools import cache
from itertools import islice, pairwise
from pathlib import Path
from typing import Any, Literal

import yaml
from openai import OpenAI
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageOps, ImageSequence
from pydantic import BaseModel, ConfigDict, ValidationError

from showroom.manifest.loader import MANIFEST_NAMES, ManifestError
from showroom.manifest.schema import Identifier

logger = logging.getLogger(__name__)

SIZE = 192
"""Width and height of every preview in px."""
FRAMES = 20
"""Frames of a Pillow animation (procedural planet or AI still)."""
LOOP_MS = 2400
"""Length of one animation loop in ms."""
MAX_GIF_BYTES = 300_000
MAX_PNG_BYTES = 150_000
DEFAULT_IMAGE_MODEL = "gpt-image-2.6-flare"
"""Image model when ``OPENAI_IMAGE_MODEL`` is not set."""
TOPIC_PALETTE = ("#38bdf8", "#a78bfa", "#34d399", "#f472b6", "#fbbf24", "#fb923c")
"""Accent colours of the space view (``TOPIC_PALETTE`` in ``frontend/src/data/useProjects.ts``)."""
SPACE = (4, 6, 15)
"""``#04060f``, the darkest background of the space view; GIF pixels with partial alpha are
blended onto it, because GIF has only on/off transparency."""

# Gradient stops (offset, opacity) of SpaceView's planet-light and planet-shadow.
_LIGHT = ((0.0, 0.75), (0.45, 0.08), (1.0, 0.0))
_SHADOW = ((0.35, 0.0), (1.0, 0.75))
_SCALE = 2  # the planet is drawn at 2x and scaled down: smooth edge and highlight
_RADIUS = 64  # planet radius in px; the glow fills the rest of the half width (96)
_TEX_W, _TEX_H = 128, 256  # texture tile; with 4 tiles around, texels cover equal angles
_TILES = 4  # tiles around the planet; one tile scrolls by per loop: seamless and slow
_ALPHA_CUTOFF = 16  # GIF pixels with less alpha become transparent
_ZOOM = 0.08  # extra scale at the middle of the AI still's zoom loop
_GIF_FRAMES = 16  # frames asked from the image model (its maximum); longer GIFs are cut
_STILL_SIZE = "816x816"  # smallest square above the API's floor of 655,360 px, multiple of 16
_MAX_AI_BYTES = 20_000_000  # decoded image from the API
_MAX_AI_PIXELS = 3840 * 2160  # largest image size the API makes
_GIF_REJECTED = {400, 403}  # HTTP status when the model or the account has no GIF output
_MAX_MANIFEST_BYTES = 256 * 1024


class Preview(BaseModel):
    """Animated preview of one project.

    :ivar gif: Looping GIF, transparent outside the planet.
    :ivar png: First frame with alpha, for a CSS animation.
    :ivar source: ``"ai"`` when the image model drew it, else ``"procedural"``.
    """

    gif: bytes
    png: bytes
    source: Literal["ai", "procedural"]


class _Rejected(Exception):
    """The image model's answer breaks a limit; the message is ours, so it may be logged."""


def make_preview(
    project_id: str,
    name: str,
    one_liner: str,
    topic: str | None = None,
    *,
    accent: str | None = None,
    use_ai: bool = False,
    image_client: Any = None,
) -> Preview:
    """Make the preview of one project; never raises because of the image model.

    The image model is a paid call, so it runs only on an opt-in: ``use_ai=True`` with
    ``OPENAI_API_KEY`` set, or an injected ``image_client``. A key that is set for the chat
    alone is not enough. If the call fails or its answer breaks a limit, a warning is logged and
    the procedural planet is returned instead.

    :param project_id: Prototype id; seeds the procedural planet.
    :param name: Project name, for the image prompt.
    :param one_liner: One-sentence description, for the image prompt.
    :param topic: Topic, for the prompt; picks the colour when no accent is given.
    :param accent: Colour of the planet on the map, e.g. ``"#a78bfa"``.
    :param use_ai: Allow the image model with the key from ``OPENAI_API_KEY``.
    :param image_client: OpenAI client, or any object with the same ``images.generate``; an
        opt-in by itself.
    :returns: The preview.
    """
    if image_client is not None or (use_ai and os.environ.get("OPENAI_API_KEY", "").strip()):
        try:
            # The SDK default would wait up to 600 s and retry twice per request.
            client = image_client or OpenAI(timeout=60.0, max_retries=0)
            return _ai_preview(client, name, one_liner, topic, accent)
        except _Rejected as exc:
            logger.warning("AI image of %s rejected, drawing a planet instead: %s", project_id, exc)
        except Exception as exc:  # any provider or decoding error: the caller still gets a preview
            logger.warning(
                "AI preview of %s failed (%s), drawing a planet instead", project_id, _describe(exc)
            )
    return procedural_preview(project_id, topic, accent)


def procedural_preview(
    project_id: str, topic: str | None = None, accent: str | None = None
) -> Preview:
    """Draw a rotating planet that is the same for the same id and colour; no network.

    :param project_id: Seeds bands or craters and the axis tilt.
    :param topic: Picks a colour from :data:`TOPIC_PALETTE` when no accent is given.
    :param accent: Colour of the planet on the map, e.g. ``"#a78bfa"``. Pass it, so that the
        preview matches the planet.
    :returns: The preview, with ``source="procedural"``.
    """
    rng = random.Random(hashlib.sha256(project_id.encode()).digest())
    color = ImageColor.getrgb(accent)[:3] if accent else _topic_color(topic or project_id)
    return _preview(_planet_frames(rng, color), "procedural")


def _topic_color(key: str) -> tuple[int, int, int]:
    """Palette colour by a stable hash of ``key``, used when no accent is given.

    The map assigns its palette to topics in alphabetical order, so this colour can differ from
    the planet on the map; callers that know the map's accent pass it instead.
    """
    digest = hashlib.sha256(key.encode()).digest()
    return ImageColor.getrgb(TOPIC_PALETTE[digest[0] % len(TOPIC_PALETTE)])[:3]


def _describe(exc: Exception) -> str:
    """Exception type and HTTP status; never the message, which can echo prompts or keys."""
    status = getattr(exc, "status_code", None)
    return f"{type(exc).__name__}, HTTP {status}" if status else type(exc).__name__


def _prompt(name: str, one_liner: str, topic: str | None, accent: str | None) -> str:
    """Image prompt: a symbol of the idea, never a picture of features the project may not have."""
    topic_part = f" Topic: {topic}." if topic else ""
    color_part = f" Main colour: {accent}." if accent else ""
    return (
        f"A small stylized planet or emblem that symbolizes this project. {name}: {one_liner}"
        f"{topic_part}{color_part} One round shape in the centre on a dark space background with"
        " faint stars. Symbolic only: no text, no letters, no logos, no user interface, no app"
        " screens."
    )


def _ai_preview(
    client: Any, name: str, one_liner: str, topic: str | None, accent: str | None
) -> Preview:
    """Make the preview from the image model and check that it moves and fits the byte limit.

    :raises _Rejected: If the GIF has fewer than 2 frames or more than :data:`MAX_GIF_BYTES`.
    """
    preview = _preview(_ai_frames(client, name, one_liner, topic, accent), "ai")
    frames = Image.open(io.BytesIO(preview.gif)).n_frames
    if frames < 2:  # Pillow merges identical frames, so a plain still gives a static GIF
        raise _Rejected("the GIF has only one frame")
    if len(preview.gif) > MAX_GIF_BYTES:
        raise _Rejected(f"the GIF has {len(preview.gif)} bytes")
    return preview


def _ai_frames(
    client: Any, name: str, one_liner: str, topic: str | None, accent: str | None
) -> list[Image.Image]:
    """Ask the image model for an animated GIF, else for a still that is then animated.

    :returns: RGBA frames of :data:`SIZE` px, at most :data:`FRAMES`.
    :raises _Rejected: If the image or one of its frames is larger than :data:`_MAX_AI_PIXELS`.
    """
    model = os.environ.get("OPENAI_IMAGE_MODEL") or DEFAULT_IMAGE_MODEL
    prompt = _prompt(name, one_liner, topic, accent)
    try:
        raw = _generate(
            client,
            model,
            f"{prompt} The planet turns slowly and the animation loops seamlessly.",
            output_format="gif",
            frame_count=_GIF_FRAMES,
            frame_duration_ms=LOOP_MS // _GIF_FRAMES,
            size="auto",  # the GIF pixel budget per frame is not published; the API picks
        )
    except Exception as exc:
        # Only a rejected GIF request is worth a second paid call; quota or timeout errors are not.
        if getattr(exc, "status_code", None) not in _GIF_REJECTED:
            raise
        logger.warning("Animated image request rejected (%s), asking for a still", _describe(exc))
        raw = _generate(client, model, prompt, output_format="png", size=_STILL_SIZE)
    image = _check_pixels(Image.open(io.BytesIO(raw)))  # reads the header only
    if getattr(image, "is_animated", False):
        # Seeking a frame can grow the canvas, so each frame is checked before it is decoded.
        return [
            _round(
                _check_pixels(frame).convert("RGB").resize((SIZE, SIZE), Image.Resampling.LANCZOS)
            )
            for frame in islice(ImageSequence.Iterator(image), _GIF_FRAMES)
        ]
    return _zoom_frames(image.convert("RGB"))


def _check_pixels(image: Image.Image) -> Image.Image:
    """Return ``image`` if its canvas has at most :data:`_MAX_AI_PIXELS`.

    :raises _Rejected: If it has more.
    """
    if image.width * image.height > _MAX_AI_PIXELS:
        raise _Rejected(f"the image has {image.width} x {image.height} px")
    return image


def _generate(client: Any, model: str, prompt: str, **options: Any) -> bytes:
    """Call the Image API once and decode the first image.

    :raises _Rejected: If the image has more than :data:`_MAX_AI_BYTES`.
    """
    response = client.images.generate(model=model, prompt=prompt, n=1, quality="low", **options)
    data = response.data[0].b64_json
    if len(data) > _MAX_AI_BYTES * 4 // 3 + 4:  # base64 needs 4 characters per 3 bytes
        raise _Rejected(f"the image has more than {_MAX_AI_BYTES} bytes")
    return base64.b64decode(data)


def _zoom_frames(still: Image.Image) -> list[Image.Image]:
    """Animate a still with a gentle zoom in and out, cut from the full-size image."""
    side = min(still.size)
    left, top = (still.width - side) / 2, (still.height - side) / 2
    frames = []
    for i in range(FRAMES):
        crop = side / (1 + _ZOOM * (1 - math.cos(2 * math.pi * i / FRAMES)) / 2)
        inset = (side - crop) / 2
        box = (left + inset, top + inset, left + inset + crop, top + inset + crop)
        frames.append(_round(still.resize((SIZE, SIZE), Image.Resampling.LANCZOS, box=box)))
    return frames


def _round(frame: Image.Image) -> Image.Image:
    """Cut a frame round with a soft edge, so a square picture blends into the page."""
    frame = frame.convert("RGBA")
    frame.putalpha(_soft_mask())
    return frame


@cache
def _soft_mask() -> Image.Image:
    """Round alpha mask: opaque inside, fading to 0 over the outer 15 % of the radius."""
    c = SIZE / 2
    alpha = (
        round(255 * min(1.0, max(0.0, (1 - math.hypot(x + 0.5 - c, y + 0.5 - c) / c) / 0.15)))
        for y in range(SIZE)
        for x in range(SIZE)
    )
    return Image.frombytes("L", (SIZE, SIZE), bytes(alpha))


def _planet_frames(rng: random.Random, color: tuple[int, int, int]) -> list[Image.Image]:
    """Rotation frames of a textured planet.

    Each pixel of the disc gets its texture position on a sphere once; every frame then scrolls
    the texture by 1/FRAMES of a tile, so the last frame flows into the first.
    """
    texels = _texture(rng, color).get_flattened_data()
    side, radius = SIZE * _SCALE, _RADIUS * _SCALE
    centre = side / 2
    tilt = math.radians(rng.uniform(-25, 25))
    cos_t, sin_t = math.cos(tilt), math.sin(tilt)
    lookup = []  # (pixel index, texture column before scrolling, start of the texture row)
    light, shadow = bytearray(side * side), bytearray(side * side)
    for y in range(side):
        for x in range(side):
            dx, dy = (x + 0.5 - centre) / radius, (y + 0.5 - centre) / radius
            if dx * dx + dy * dy >= 1:
                continue
            ax, ay = dx * cos_t - dy * sin_t, dx * sin_t + dy * cos_t  # tilted axis
            lon = math.atan2(ax, math.sqrt(max(0.0, 1 - ax * ax - ay * ay)))
            row = min(_TEX_H - 1, int((math.asin(ay) / math.pi + 0.5) * _TEX_H))
            column = (lon / (2 * math.pi) + 1) * _TILES * _TEX_W  # +1 turn: never negative
            index = y * side + x
            lookup.append((index, column, row * _TEX_W))
            # Same gradients as the SVG planets (objectBoundingBox units, here in radii).
            light[index] = round(255 * _stops(math.hypot(dx + 0.3, dy + 0.4) / 1.4, _LIGHT))
            shadow[index] = round(255 * _stops(math.hypot(dx - 0.4, dy - 0.5) / 1.5, _SHADOW))
    light_layer = _layer((255, 255, 255), Image.frombytes("L", (side, side), bytes(light)))
    shadow_layer = _layer((2, 6, 23), Image.frombytes("L", (side, side), bytes(shadow)))
    # One sub-pixel smaller than the textured disc, so no unset pixel shows at the edge.
    disc = _disc(side, radius - 1, 255)
    glow = _layer(
        color, _disc(side, radius * 1.1, 120).filter(ImageFilter.GaussianBlur(radius / 7))
    )
    blank = [(0, 0, 0)] * (side * side)
    frames = []
    for i in range(FRAMES):
        shift = i * _TEX_W / FRAMES
        pixels = blank.copy()
        for index, column, row in lookup:
            pixels[index] = texels[row + int(column - shift) % _TEX_W]
        planet = Image.new("RGB", (side, side))
        planet.putdata(pixels)
        planet = planet.convert("RGBA")
        planet.alpha_composite(light_layer)
        planet.alpha_composite(shadow_layer)
        planet.putalpha(disc)
        frame = glow.copy()
        frame.alpha_composite(planet)
        frames.append(frame.resize((SIZE, SIZE), Image.Resampling.LANCZOS))
    return frames


def _texture(rng: random.Random, color: tuple[int, int, int]) -> Image.Image:
    """One texture tile in shades of ``color`` that repeats seamlessly to the left and right.

    Half of the ids get gas bands with a storm, the other half craters on rock. Towards the
    poles the tile fades to the plain colour, which hides the pinch of the sphere mapping there.
    """
    shade = _noise(rng, 8)
    if rng.random() < 0.5:
        waves = [
            (rng.uniform(0.4, 1), rng.randint(3, 12), rng.uniform(0, math.tau)) for _ in range(3)
        ]
        profile = [
            sum(a * math.sin(f * math.pi * v / _TEX_H + p) for a, f, p in waves)
            for v in range(_TEX_H)
        ]
        low, high = min(profile), max(profile)
        shade = Image.blend(_rows([(b - low) / (high - low) for b in profile]), shade, 0.25)
        x, y = rng.uniform(0, _TEX_W), rng.uniform(0.35, 0.65) * _TEX_H
        _wrapped_ellipse(ImageDraw.Draw(shade), x, y, rng.uniform(10, 16), rng.uniform(5, 8), 235)
    else:
        draw = ImageDraw.Draw(shade)
        for _ in range(rng.randint(8, 14)):
            x, y, r = rng.uniform(0, _TEX_W), rng.uniform(0.2, 0.8) * _TEX_H, rng.uniform(4, 11)
            _wrapped_ellipse(draw, x + r * 0.15, y + r * 0.15, r, r, 215)  # lit rim
            _wrapped_ellipse(draw, x, y, r, r, 70)  # crater floor
    shade = _seamless(shade, lambda strip: strip.filter(ImageFilter.GaussianBlur(1.5)))
    poles = _rows([min(1.0, 2.5 * math.sin(math.pi * (v + 0.5) / _TEX_H)) for v in range(_TEX_H)])
    shade = Image.composite(shade, Image.new("L", shade.size, 128), poles)
    dark, light = _mix(color, SPACE, 0.6), _mix(color, (255, 255, 255), 0.45)
    return ImageOps.colorize(shade, black=dark, white=light, mid=color)


def _rows(values: list[float]) -> Image.Image:
    """Texture tile with one value (0 to 1) per row, the same in every column."""
    column = Image.new("L", (1, _TEX_H))
    column.putdata([round(255 * v) for v in values])
    return column.resize((_TEX_W, _TEX_H))


def _noise(rng: random.Random, cells: int) -> Image.Image:
    """Smooth value noise of one texture tile, ``cells`` square cells wide."""
    rows = cells * _TEX_H // _TEX_W
    small = Image.new("L", (cells, rows))
    small.putdata([rng.randrange(256) for _ in range(cells * rows)])
    return _seamless(
        small, lambda strip: strip.resize((3 * _TEX_W, _TEX_H), Image.Resampling.BICUBIC)
    )


def _seamless(tile: Image.Image, process: Callable[[Image.Image], Image.Image]) -> Image.Image:
    """Apply ``process`` to three copies side by side and keep the middle third.

    The middle of a periodic strip is periodic too, so the result still tiles left to right.
    """
    strip = Image.new(tile.mode, (3 * tile.width, tile.height))
    for i in range(3):
        strip.paste(tile, (i * tile.width, 0))
    strip = process(strip)
    third = strip.width // 3
    return strip.crop((third, 0, 2 * third, strip.height))


def _wrapped_ellipse(
    draw: ImageDraw.ImageDraw, x: float, y: float, rx: float, ry: float, fill: int
) -> None:
    """Draw an ellipse and its copies one tile to the left and right, so it can cross the seam."""
    for dx in (-_TEX_W, 0, _TEX_W):
        draw.ellipse((x + dx - rx, y - ry, x + dx + rx, y + ry), fill=fill)


def _stops(t: float, stops: Sequence[tuple[float, float]]) -> float:
    """Value of a linear gradient at offset ``t``; padded beyond the first and last stop."""
    if t <= stops[0][0]:
        return stops[0][1]
    for (t0, v0), (t1, v1) in pairwise(stops):
        if t <= t1:
            return v0 + (v1 - v0) * (t - t0) / (t1 - t0)
    return stops[-1][1]


def _layer(color: tuple[int, int, int], alpha: Image.Image) -> Image.Image:
    """Single-colour RGBA layer with the given alpha."""
    layer = Image.new("RGBA", alpha.size, (*color, 0))
    layer.putalpha(alpha)
    return layer


def _disc(side: int, radius: float, value: int) -> Image.Image:
    """Antialiased filled circle in the middle of an L image (drawn at 4x, then scaled down)."""
    big = Image.new("L", (4 * side, 4 * side), 0)
    c, r = 2 * side, 4 * radius
    ImageDraw.Draw(big).ellipse((c - r, c - r, c + r, c + r), fill=value)
    return big.resize((side, side), Image.Resampling.BOX)


def _mix(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    """Blend colour ``a`` towards ``b`` by ``t`` (0 to 1)."""
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b, strict=True))


def _preview(frames: list[Image.Image], source: Literal["ai", "procedural"]) -> Preview:
    """Encode RGBA frames as GIF and the first frame as PNG, both within their size limits."""
    return Preview(gif=_encode_gif(frames), png=_encode_png(frames[0]), source=source)


def _encode_gif(frames: list[Image.Image]) -> bytes:
    """Looping GIF, within :data:`MAX_GIF_BYTES` for up to 20 frames.

    Fewer colours come first, then fewer frames with longer delays (the loop keeps its length).
    The last try (32 colours, every 4th frame) fits for up to 20 frames: LZW needs at most 12 bits
    per pixel, and 5 frames of 192 x 192 px are 277 KB at most. Every path keeps to 20 frames
    (:data:`FRAMES`, :data:`_GIF_FRAMES`), and the AI path checks the result again.
    """
    for step in (1, 2, 4):
        for colors in (256, 128, 64, 32):
            data = _gif_bytes(frames[::step], colors)
            if len(data) <= MAX_GIF_BYTES:
                return data
    return data


def _gif_bytes(frames: list[Image.Image], colors: int) -> bytes:
    """Encode frames with one shared palette of ``colors`` entries, the last one transparent."""
    matte = Image.new("RGBA", (SIZE, SIZE), (*SPACE, 255))
    opaque = [Image.alpha_composite(matte, frame).convert("RGB") for frame in frames]
    strip = Image.new("RGB", (SIZE * len(opaque), SIZE))
    for i, frame in enumerate(opaque):
        strip.paste(frame, (i * SIZE, 0))
    # A shared palette keeps colours from flickering; no dithering keeps LZW runs long.
    palette = strip.quantize(colors - 1, dither=Image.Dither.NONE)
    clear = colors - 1
    indexed = []
    for frame, rgba in zip(opaque, frames, strict=True):
        image = frame.quantize(palette=palette, dither=Image.Dither.NONE)
        image.paste(
            clear, mask=rgba.getchannel("A").point(lambda a: 255 if a < _ALPHA_CUTOFF else 0)
        )
        indexed.append(image)
    buffer = io.BytesIO()
    indexed[0].save(
        buffer,
        "GIF",
        save_all=True,
        append_images=indexed[1:],
        duration=round(LOOP_MS / len(indexed)),
        loop=0,
        disposal=2,
        transparency=clear,
        optimize=False,
    )
    return buffer.getvalue()


def _encode_png(frame: Image.Image) -> bytes:
    """PNG with alpha of at most :data:`MAX_PNG_BYTES`; a 256-colour palette if it is larger."""
    data = _png_bytes(frame)
    if len(data) > MAX_PNG_BYTES:
        data = _png_bytes(frame.quantize(256))  # 1 byte per pixel: under 40 KB at 192 px
    return data


def _png_bytes(image: Image.Image) -> bytes:
    """Encode an image as optimized PNG."""
    buffer = io.BytesIO()
    image.save(buffer, "PNG", optimize=True)
    return buffer.getvalue()


class _ManifestFields(BaseModel):
    """The fields of showroom.yaml that a preview needs."""

    model_config = ConfigDict(extra="ignore")

    id: Identifier
    name: str
    one_liner: str
    topic: str | None = None


def _read_manifest(folder: Path) -> Any:
    """Parse the showroom.yaml of a prototype folder.

    The folder and the file are opened without following a symlink, the file must be a regular
    file, and at most :data:`_MAX_MANIFEST_BYTES` are read: its fields can go to the image
    model, so they must come from inside the selected folder.

    :raises ManifestError: If no manifest can be read that way, or it is not valid YAML.
    """
    try:
        folder_fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        # A symlink gives ENOTDIR here, like a plain file does; name the real cause.
        problem = "is a symlink" if folder.is_symlink() else f"cannot be opened: {exc.strerror}"
        raise ManifestError([f"the folder {problem}"]) from exc
    try:
        for name in MANIFEST_NAMES:
            try:
                fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder_fd)
            except FileNotFoundError:
                continue
            except OSError as exc:
                problem = (
                    "is a symlink"
                    if exc.errno == errno.ELOOP
                    else f"cannot be read: {exc.strerror}"
                )
                raise ManifestError([f"{name} {problem}"]) from exc
            with os.fdopen(fd, "rb") as handle:
                if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
                    raise ManifestError([f"{name} is not a regular file"])
                data = handle.read(_MAX_MANIFEST_BYTES + 1)
            if len(data) > _MAX_MANIFEST_BYTES:
                raise ManifestError([f"{name} is larger than {_MAX_MANIFEST_BYTES} bytes"])
            try:
                return yaml.safe_load(data)
            except (yaml.YAMLError, ValueError, RecursionError) as exc:
                # An invalid date such as 2026-02-30 raises ValueError, deep nesting RecursionError.
                raise ManifestError([f"{name} is not valid YAML: {exc}"]) from exc
    finally:
        os.close(folder_fd)
    raise ManifestError(["no showroom.yaml"])


def _write_atomic(path: Path, data: bytes) -> None:
    """Write through a temporary file in the same folder, then rename it over ``path``.

    The rename replaces a symlink at ``path`` instead of writing to the file it points to. The
    file keeps the owner-only mode 0600 of :func:`tempfile.mkstemp`, so a private umask is never
    widened.
    """
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
        os.replace(temp, path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _accent_argument(value: str) -> str:
    """Check the --accent value: a colour like ``#a78bfa``."""
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", value):
        raise argparse.ArgumentTypeError("expected a colour like #a78bfa")
    return value


def main(argv: list[str] | None = None) -> int:
    """Write ``<id>.gif`` and ``<id>.png`` for each prototype folder.

    A folder that fails is reported on stderr, and the other folders are still written.

    :param argv: Command line arguments; defaults to ``sys.argv[1:]``.
    :returns: 0 if every folder worked, else 1.
    """
    parser = argparse.ArgumentParser(
        prog="python -m showroom.agent.preview", description="Make animated project previews."
    )
    parser.add_argument(
        "folders", nargs="+", type=Path, help="prototype folders with showroom.yaml"
    )
    parser.add_argument("--out", type=Path, required=True, help="output folder")
    parser.add_argument(
        "--accent", type=_accent_argument, help="planet colour on the map, e.g. #a78bfa"
    )
    parser.add_argument(
        "--ai", action="store_true", help="use the paid image model (OPENAI_API_KEY)"
    )
    args = parser.parse_args(argv)
    if args.ai and not os.environ.get("OPENAI_API_KEY", "").strip():
        parser.error("--ai needs OPENAI_API_KEY")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    args.out.mkdir(parents=True, exist_ok=True)
    failed = 0
    for folder in args.folders:
        try:
            fields = _ManifestFields.model_validate(_read_manifest(folder))
            preview = make_preview(
                fields.id,
                fields.name,
                fields.one_liner,
                fields.topic,
                accent=args.accent,
                use_ai=args.ai,
            )
            _write_atomic(args.out / f"{fields.id}.gif", preview.gif)
            _write_atomic(args.out / f"{fields.id}.png", preview.png)
        except (ManifestError, ValidationError, OSError) as exc:
            print(f"{folder}: {exc}", file=sys.stderr)
            failed += 1
        else:
            print(
                f"{fields.id}: {preview.source}, GIF {len(preview.gif)} B, PNG {len(preview.png)} B"
            )
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
