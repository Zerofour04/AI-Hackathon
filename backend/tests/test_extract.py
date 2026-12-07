from showroom.ingestion.extract import extract_mermaid
from showroom.ingestion.github import parse_github_url

MARKDOWN = """# Title

Intro text.

## Architecture

```mermaid
flowchart LR
    A --> B
```

```python
print("not a diagram")
```

### Data flow

```mermaid
sequenceDiagram
    A->>B: hello
```
"""


def test_extract_mermaid_blocks_with_closest_heading():
    diagrams = extract_mermaid(MARKDOWN, "README.md")
    assert [d.title for d in diagrams] == ["Architecture", "Data flow"]
    assert diagrams[0].mermaid == "flowchart LR\n    A --> B"
    assert all(d.source_path == "README.md" for d in diagrams)


def test_extract_mermaid_without_heading():
    diagrams = extract_mermaid("```mermaid\ngraph TD\n  X\n```\n", "a.md")
    assert diagrams[0].title is None


def test_parse_github_url():
    ref = parse_github_url("https://github.com/Zerofour04/AI-Hackathon.git")
    assert (ref.owner, ref.repo, ref.ref) == ("Zerofour04", "AI-Hackathon", None)
    ref = parse_github_url("https://github.com/team/app/tree/dev")
    assert ref.ref == "dev"
    assert ref.canonical_url == "https://github.com/team/app/tree/dev"


def test_heading_title_does_not_cross_lines():
    diagrams = extract_mermaid("#\n\n```mermaid\ngraph TD\n```\n", "a.md")
    assert diagrams[0].title is None


def test_many_diagrams_are_capped():
    markdown = "```mermaid\ngraph TD\n```\n" * 100
    assert len(extract_mermaid(markdown, "a.md")) == 20


def test_parse_github_url_with_subfolder():
    ref = parse_github_url("https://github.com/team/mono/tree/main/prototypes/invoice-ai")
    assert (ref.ref, ref.subdir) == ("main", "prototypes/invoice-ai")
    assert ref.canonical_url == "https://github.com/team/mono/tree/main/prototypes/invoice-ai"


def test_parse_github_url_rejects_parent_folder():
    import pytest

    from showroom.ingestion.github import GitHubError

    with pytest.raises(GitHubError):
        parse_github_url("https://github.com/team/mono/tree/main/../x")
