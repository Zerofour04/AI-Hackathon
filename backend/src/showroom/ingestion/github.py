"""Download a prototype repository from GitHub as a tarball (no git needed)."""

import re
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx

GITHUB_URL = re.compile(
    r"^https://github\.com/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)(?:\.git)?"
    r"(?:/tree/(?P<ref>[^/?#]+)(?:/(?P<subdir>[^?#]+?))?)?/?$"
)
API = "https://api.github.com"
MAX_ARCHIVE_MEMBERS = 20_000
UNCOMPRESSED_FACTOR = 4  # unpacked size may be at most 4x the download limit


class GitHubError(Exception):
    pass


@dataclass(frozen=True)
class RepoRef:
    owner: str
    repo: str
    ref: str | None  # branch or tag; None means the default branch
    subdir: str | None = None  # prototype folder inside a monorepo

    @property
    def canonical_url(self) -> str:
        url = f"https://github.com/{self.owner}/{self.repo}"
        if self.ref:
            url += f"/tree/{self.ref}"
        if self.subdir:
            url += f"/{self.subdir}"
        return url


def parse_github_url(url: str) -> RepoRef:
    match = GITHUB_URL.match(url.strip())
    if not match:
        raise GitHubError(
            "expected a URL like https://github.com/<owner>/<repo>[/tree/<branch>[/<folder>]]"
        )
    subdir = match["subdir"]
    if subdir and (".." in subdir.split("/") or subdir.startswith("/")):
        raise GitHubError("invalid folder in URL")
    return RepoRef(match["owner"], match["repo"], match["ref"], subdir)


class GitHubClient:
    def __init__(self, token: str | None = None, max_bytes: int = 50 * 1024 * 1024):
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "ai-showroom"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self._http = httpx.Client(headers=headers, timeout=30, follow_redirects=True)
        self._max_bytes = max_bytes

    def latest_commit_sha(self, ref: RepoRef) -> str:
        response = self._http.get(f"{API}/repos/{ref.owner}/{ref.repo}/commits/{ref.ref or 'HEAD'}")
        if response.status_code == 404:
            raise GitHubError(f"repository or branch not found: {ref.canonical_url}")
        response.raise_for_status()
        return response.json()["sha"]

    def download(self, ref: RepoRef, sha: str, dest: Path) -> Path:
        """Download and unpack the repo at `sha` into `dest`. Returns the repo root."""
        with tempfile.TemporaryFile() as archive:
            url = f"{API}/repos/{ref.owner}/{ref.repo}/tarball/{sha}"
            with self._http.stream("GET", url) as response:
                response.raise_for_status()
                size = 0
                for chunk in response.iter_bytes():
                    size += len(chunk)
                    if size > self._max_bytes:
                        raise GitHubError(f"repository is larger than {self._max_bytes} bytes")
                    archive.write(chunk)
            archive.seek(0)
            with tarfile.open(fileobj=archive, mode="r:gz") as tar:
                members = self._checked_members(tar)
                tar.extractall(dest, members=members, filter="data")

        roots = [p for p in dest.iterdir() if p.is_dir()]
        if len(roots) != 1:
            raise GitHubError("unexpected tarball layout")
        return roots[0]

    def _checked_members(self, tar: tarfile.TarFile) -> list[tarfile.TarInfo]:
        """Guard against decompression bombs before anything is written to disk."""
        total = 0
        members = []
        for member in tar:
            members.append(member)
            if len(members) > MAX_ARCHIVE_MEMBERS:
                raise GitHubError(f"repository has more than {MAX_ARCHIVE_MEMBERS} files")
            total += member.size
            if total > self._max_bytes * UNCOMPRESSED_FACTOR:
                raise GitHubError("repository is too large when unpacked")
        return members

    def close(self) -> None:
        self._http.close()
