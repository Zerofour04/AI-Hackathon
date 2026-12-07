# Meeting Notes Assistant

Upload a meeting recording and get a summary, the decisions made and a list of action items
with owners.

## Pipeline

```mermaid
flowchart LR
    Rec[Recording] --> STT[Speech to text]
    STT --> Sum[LLM summary]
    Sum --> Items[Action item extraction]
    Items --> Export[Export: Markdown / CSV]
```

## Status

Hackathon prototype. The showroom demo is based on screenshots.
