# Harbourline Housing — Policy Assistant (Pilot Prototype, Group 1)

An internal, staff-facing AI policy assistant for Harbourline Housing contact centre advisers taking live phone calls. Answers are grounded strictly in Harbourline's six in-scope policies (`REP`, `ARR`, `ASB`, `ADP`, `COM`, `TEN`), cite exact policy section IDs, and block tenant personal data before any external API call is sent.

## System Architecture

```mermaid
flowchart LR
    A[Adviser Query<br/>Streamlit UI] --> B{Pre-Send PII Guardrail<br/>guardrails.py}
    B -- PII Detected --> C[Hard Block & Warning<br/>No API Call Sent]
    B -- Clean Query --> D[Prompt Builder<br/>assistant.py + 6 Policies]
    D --> E[OpenRouter API<br/>mistralai/mistral-small-2603]
    E --> F[Cited Policy Guidance<br/>+ Next Step]
    E --> G[(Metadata-Only Log<br/>logs/calls.jsonl)]
