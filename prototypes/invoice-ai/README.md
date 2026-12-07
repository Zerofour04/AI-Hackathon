# Invoice AI

Invoice AI reads PDF invoices, extracts every line item and flags amounts that look unusual
compared to earlier invoices from the same supplier.

## How it works

1. A PDF is uploaded.
2. Text and table structure are extracted from the PDF.
3. A language model maps the content to line items (description, quantity, unit price, total).
4. Each supplier's history is used to flag outliers.

## Architecture

```mermaid
flowchart LR
    Upload[PDF upload] --> Parser[PDF parser]
    Parser --> LLM[LLM line-item extraction]
    LLM --> DB[(Invoice history)]
    DB --> Anomaly[Anomaly check]
    Anomaly --> UI[Review screen]
```

## Status

This is a hackathon prototype, not a product. It runs on sample data only.
