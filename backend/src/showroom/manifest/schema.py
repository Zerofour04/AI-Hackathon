"""Pydantic schema for showroom.yaml, the contract every prototype ships.

See docs/PROJECT.md §4. Keep this file, template/showroom.yaml and the docs in sync.
"""

from pathlib import PurePosixPath
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

Identifier = Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=64)]
HttpUrl = Annotated[str, Field(pattern=r"^https?://\S+$")]
EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


def _relative_path(value: str) -> str:
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or "\\" in value:
        raise ValueError("must be a relative path inside the repository")
    return value


RelativePath = Annotated[str, AfterValidator(_relative_path)]

IMAGE_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")


def _image_path(value: str) -> str:
    if not value.lower().endswith(IMAGE_EXTENSIONS):
        raise ValueError(f"must be an image ({', '.join(IMAGE_EXTENSIONS)})")
    return value


ImagePath = Annotated[RelativePath, AfterValidator(_image_path)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Team(_Strict):
    name: str
    contact: str | None = None


class Link(_Strict):
    label: str = Field(min_length=1, max_length=100)
    url: HttpUrl


class Contact(_Strict):
    name: str = Field(min_length=1, max_length=100)
    role: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, pattern=EMAIL_PATTERN, max_length=200)


class Demo(_Strict):
    mode: Literal["live", "captured"]
    url: HttpUrl | None = None
    reset_url: HttpUrl | None = None


class Anchor(_Strict):
    id: Identifier
    description: str


class Region(_Strict):
    """Highlight area on a captured image, in relative coordinates (0 to 1)."""

    x: float = Field(ge=0, le=1)
    y: float = Field(ge=0, le=1)
    w: float = Field(gt=0, le=1)
    h: float = Field(gt=0, le=1)
    label: str | None = None


class Step(_Strict):
    id: Identifier
    title: str
    explanation: str
    anchor: Identifier | None = None  # live mode
    image: ImagePath | None = None  # captured mode
    regions: list[Region] = []


class Docs(_Strict):
    readme: RelativePath = "README.md"
    faq: RelativePath | None = None
    extra: list[RelativePath] = []


class Manifest(_Strict):
    schema_version: Literal[1] = 1
    id: Identifier
    name: str
    status: Literal["prototype", "pilot"] = "prototype"
    one_liner: str
    problem: str
    audience: list[str] = Field(min_length=1)
    team: Team
    demo: Demo
    anchors: list[Anchor] = []
    steps: list[Step] = Field(min_length=3, max_length=5)
    limits: list[str] = Field(min_length=1)
    docs: Docs = Docs()

    # Project card fields for the showroom frontend (GET /api/projects)
    topic: str | None = Field(default=None, max_length=60, description="Category, e.g. Finance")
    size: str | None = Field(default=None, max_length=60, description="e.g. '3 people'")
    goal: str | None = Field(default=None, max_length=1000, description="Defaults to one_liner")
    challenges: list[str] = Field(default=[], max_length=10)
    learnings: list[str] = Field(default=[], max_length=10)
    links: list[Link] = Field(default=[], max_length=10)
    contacts: list[Contact] = Field(default=[], max_length=10)
    # Optional preview image (e.g. an animated GIF), served at /api/assets/{id}/{preview}.
    preview: ImagePath | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "Manifest":
        _ensure_unique("step", [s.id for s in self.steps])
        _ensure_unique("anchor", [a.id for a in self.anchors])

        if self.demo.mode == "live":
            if not self.demo.url:
                raise ValueError("demo.url is required in live mode")
            anchor_ids = {a.id for a in self.anchors}
            for step in self.steps:
                if not step.anchor:
                    raise ValueError(f"step '{step.id}' needs an anchor in live mode")
                if step.anchor not in anchor_ids:
                    raise ValueError(
                        f"step '{step.id}' references unknown anchor '{step.anchor}' "
                        f"(declared: {sorted(anchor_ids)})"
                    )
        else:
            for step in self.steps:
                if not step.image:
                    raise ValueError(f"step '{step.id}' needs an image in captured mode")
        return self

    def referenced_files(self) -> list[str]:
        """Repository files the manifest points to (docs and captured images)."""
        files = [self.docs.readme, *self.docs.extra]
        if self.docs.faq:
            files.append(self.docs.faq)
        files += [s.image for s in self.steps if s.image]
        if self.preview:
            files.append(self.preview)
        return files


def _ensure_unique(kind: str, ids: list[str]) -> None:
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"duplicate {kind} ids: {duplicates}")
