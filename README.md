# Harbourline Housing — Policy Assistant (Pilot Prototype, Group 1)

An internal, staff-facing AI policy assistant for Harbourline Housing contact centre advisers taking live phone calls. Answers are grounded strictly in Harbourline's six in-scope policies (`REP`, `ARR`, `ASB`, `ADP`, `COM`, `TEN`), cite exact policy section IDs, and block tenant personal data before any API call is sent.

## Model Selection & Rationale (Pinned in `config.py`)
- **Assistant (`MODEL_ID`):** `mistralai/mistral-small-2603` (`temperature = 0.0`, `max_tokens = 600`)
  - **Why:** Handles the full ~8,433-token policy pack directly in the system prompt (no RAG required), achieves **1.65s mean / 2.03s p95** latency (well inside the 8.0s live-call limit), benefits from automatic prompt caching (**£0.66/month** projected for the 8-adviser pilot; **£2.07/month** for 25 advisers vs. £50/month cap), and processes inference via Mistral AI (France/EU) through OpenRouter.
- **Judge (`JUDGE_MODEL_ID`):** `openai/gpt-6-luna` (`temperature = 0.0`)
  - **Why:** Separate provider from the assistant to avoid self-favouring evaluation bias; used offline for synthetic evaluation only, never on live adviser calls.
- **Reproducibility:** Exact model IDs are pinned in `config.py` (no `-latest` aliases).

## Privacy & Governance Safeguards
- **Pre-send PII blocker (`guardrails.py`):** Hard-blocks tenancy references (`HL-XXXXXX`), UK postcodes, phone numbers, email addresses, dates of birth, street addresses, and titled/labelled names before API dispatch, while permitting anonymous vulnerability details (e.g., *"3-month-old baby, no heating"*).
- **Zero-PII, anonymous logging (`llm_client.py`):** `logs/calls.jsonl` records metadata only (`timestamp_utc`, `model`, `latency_s`, `prompt_tokens`, `completion_tokens`, `cost_usd`). No adviser IDs, usernames, or question/answer text are logged.
- **Key security:** API keys are stored strictly in `.env` (excluded via `.gitignore`) with a hard credit limit set on OpenRouter.

## Quick Start (Local / Windows + Edge)
```bash
python -m venv .venv
.venv\Scripts\activate      # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
