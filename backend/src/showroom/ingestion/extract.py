"""Extract everything the showroom needs from a prototype repository on disk."""

import re
from bisect import bisect_left
from dataclasses import dataclass
from pathlib import Path

from ..manifest.loader import ManifestError, load_manifest
from ..manifest.schema import Manifest
from ..models import Diagram, Document

MERMAID_BLOCK = re.compile(r"^```mermaid[ \t]*\n(.*?)^```", re.DOTALL | re.MULTILINE)
HEADING = re.compile(r"^#{1,6}[ \t]+([^\n]+?)[ \t]*#*[ \t]*$", re.MULTILINE)
SKIPPED_DIRS = {"node_modules", ".git", ".venv", "venv", "dist", "build", "__pycache__"}
MAX_MARKDOWN_FILES = 200
MAX_MARKDOWN_BYTES = 1024 * 1024
MAX_DIAGRAMS_PER_FILE = 20
MAX_DIAGRAMS_TOTAL = 100
MAX_ASSET_BYTES = 4 * 1024 * 1024  # Vercel Function responses are limited to 4.5 MB


@dataclass
class ExtractedPrototype:
    manifest: Manifest
    documents: list[Document]
    diagrams: list[Diagram]
    assets: list[tuple[str, Path]]  # (relative path in repo, absolute source path)


def extract_from_directory(repo_dir: Path) -> ExtractedPrototype:
    manifest = load_manifest(repo_dir)

    documents = [_read_document(repo_dir, manifest.docs.readme, "readme")]
    if manifest.docs.faq:
        documents.append(_read_document(repo_dir, manifest.docs.faq, "faq"))
    documents += [_read_document(repo_dir, path, "doc") for path in manifest.docs.extra]

    diagrams: list[Diagram] = []
    for md_file in _markdown_files(repo_dir):
        diagrams += extract_mermaid(
            md_file.read_text(encoding="utf-8", errors="replace"),
            md_file.relative_to(repo_dir).as_posix(),
        )
        if len(diagrams) >= MAX_DIAGRAMS_TOTAL:
            diagrams = diagrams[:MAX_DIAGRAMS_TOTAL]
            break

    images = [s.image for s in manifest.steps if s.image]
    if manifest.preview:
        images.append(manifest.preview)
    assets = [(path, repo_dir / path) for path in images]
    too_large = [rel for rel, path in assets if path.stat().st_size > MAX_ASSET_BYTES]
    if too_large:
        raise ManifestError([f"image larger than 4 MB: {rel}" for rel in too_large])
    return ExtractedPrototype(manifest, documents, diagrams, assets)


def extract_mermaid(markdown: str, source_path: str) -> list[Diagram]:
    """Return every ```mermaid block, titled with the closest heading above it."""
    headings = [(m.start(), m.group(1)) for m in HEADING.finditer(markdown)]
    positions = [start for start, _ in headings]
    diagrams = []
    for match in MERMAID_BLOCK.finditer(markdown):
        index = bisect_left(positions, match.start()) - 1
        diagrams.append(
            Diagram(
                title=headings[index][1] if index >= 0 else None,
                source_path=source_path,
                mermaid=match.group(1).strip(),
            )
        )
        if len(diagrams) >= MAX_DIAGRAMS_PER_FILE:
            break
    return diagrams


def _read_document(repo_dir: Path, path: str, kind: str) -> Document:
    file = repo_dir / path
    if file.stat().st_size > MAX_MARKDOWN_BYTES:
        raise ManifestError([f"document too large (max {MAX_MARKDOWN_BYTES} bytes): {path}"])
    content = file.read_text(encoding="utf-8", errors="replace")
    return Document(kind=kind, path=path, content=content)


def _markdown_files(repo_dir: Path) -> list[Path]:
    files = []
    for path in sorted(repo_dir.rglob("*.md")):
        relative_parts = path.relative_to(repo_dir).parts
        if any(part in SKIPPED_DIRS or part.startswith(".") for part in relative_parts[:-1]):
            continue
        if path.is_symlink() or not path.is_file() or path.stat().st_size > MAX_MARKDOWN_BYTES:
            continue
        files.append(path)
        if len(files) >= MAX_MARKDOWN_FILES:
            break
    return files
