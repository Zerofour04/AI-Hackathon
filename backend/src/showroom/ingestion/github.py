"""Download a prototype repository from GitHub as a tarball (no git needed)."""

import re
import tarfile
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx

GITHUB_URL = re.compile(
    r"^https://github\.com/(?P<owner>[\w.-]+)/(?P<repo>[\w.-]+?)(?:\.git)?"
    r"(?:/tree/(?P<ref>[^/?#]+))?/?$"
)
API = "https://api.github.com"


class GitHubError(Exception):
    pass


@dataclass(frozen=True)
class RepoRef:
    owner: str
    repo: str
    ref: str | None  # branch or tag; None means the default branch

    @property
    def canonical_url(self) -> str:
        base = f"https://github.com/{self.owner}/{self.repo}"
        return f"{base}/tree/{self.ref}" if self.ref else base


def parse_github_url(url: str) -> RepoRef:
    match = GITHUB_URL.match(url.strip())
    if not match:
        raise GitHubError("expected a URL like https://github.com/<owner>/<repo>[/tree/<branch>]")
    return RepoRef(match["owner"], match["repo"], match["ref"])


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
                tar.extractall(dest, filter="data")

        roots = [p for p in dest.iterdir() if p.is_dir()]
        if len(roots) != 1:
            raise GitHubError("unexpected tarball layout")
        return roots[0]

    def close(self) -> None:
        self._http.close()
