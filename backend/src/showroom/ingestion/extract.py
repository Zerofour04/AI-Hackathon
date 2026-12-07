"""Extract everything the showroom needs from a prototype repository on disk."""

import re
from dataclasses import dataclass
from pathlib import Path

from ..manifest.loader import load_manifest
from ..manifest.schema import Manifest
from ..models import Diagram, Document

MERMAID_BLOCK = re.compile(r"^```mermaid[ \t]*\n(.*?)^```", re.DOTALL | re.MULTILINE)
HEADING = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.MULTILINE)
SKIPPED_DIRS = {"node_modules", ".git", ".venv", "venv", "dist", "build", "__pycache__"}
MAX_MARKDOWN_FILES = 200
MAX_MARKDOWN_BYTES = 1024 * 1024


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

    diagrams = [
        diagram
        for md_file in _markdown_files(repo_dir)
        for diagram in extract_mermaid(
            md_file.read_text(encoding="utf-8", errors="replace"),
            md_file.relative_to(repo_dir).as_posix(),
        )
    ]

    assets = [(s.image, repo_dir / s.image) for s in manifest.steps if s.image]
    return ExtractedPrototype(manifest, documents, diagrams, assets)


def extract_mermaid(markdown: str, source_path: str) -> list[Diagram]:
    """Return every ```mermaid block, titled with the closest heading above it."""
    diagrams = []
    for match in MERMAID_BLOCK.finditer(markdown):
        headings = HEADING.findall(markdown, 0, match.start())
        diagrams.append(
            Diagram(
                title=headings[-1] if headings else None,
                source_path=source_path,
                mermaid=match.group(1).strip(),
            )
        )
    return diagrams


def _read_document(repo_dir: Path, path: str, kind: str) -> Document:
    content = (repo_dir / path).read_text(encoding="utf-8", errors="replace")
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
