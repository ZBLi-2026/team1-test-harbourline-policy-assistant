# Harbourline Housing — Policy Assistant (Pilot Prototype, Group 1)

An internal, staff-facing AI policy assistant for Harbourline Housing contact centre advisers taking live phone calls. Answers are grounded strictly in Harbourline's six in-scope policies (`REP`, `ARR`, `ASB`, `ADP`, `COM`, `TEN`), cite exact policy section IDs, and block tenant personal data before any API call is sent.

## Model Selection & Rationale (Pinned in `config.py`)
- **Assistant (`MODEL_ID`):** `mistralai/mistral-small-2603` (`temperature = 0.0`, `max_tokens = 600`)
  - **Why:** Handles the full ~8,433-token policy pack directly in the system prompt (no RAG required), achieves **1.65s mean / 2.03s p95** latency (well inside the 8.0s live-call limit), and benefits from automatic prompt caching.
- **Judge (`JUDGE_MODEL_ID`):** `openai/gpt-6-luna` (`temperature = 0.0`)
  - **Why:** Separate provider from the assistant to avoid self-favouring evaluation bias; used **offline on synthetic evaluation data only**, never on live adviser calls.
- **Reproducibility:** Exact model IDs are pinned in `config.py` (no `-latest` aliases).

## Data Processing Providers & Locations (DPIA Disclosure)
Live adviser questions pass through two organisations in sequence:
1. **OpenRouter** (routing intermediary, United States) — authenticates the request, enforces the hard credit cap, and forwards the prompt to the inference provider.
2. **Mistral AI** (inference provider for `mistralai/mistral-small-2603`, France / EU) — generates the policy answer.

*Offline evaluation only:* Synthetic test cases are graded by **OpenAI** (`openai/gpt-6-luna`) via OpenRouter. No tenant data or live adviser questions are sent to the judge model.

## Cost Estimates & Budget Cap Working
- **Budget cap:** Under **£50/month** with a hard spending cap configured on the OpenRouter API key.
- **Measured benchmark cost (`iteration-1`):** `$0.005289 USD` across 22 non-blocked queries (`~$0.000240 USD` per query).
- **Projected monthly running costs (from prototype estimates):**
  - **Pilot (8 Team B advisers, ~15–20 Qs/day):** **£0.66/month**
  - **Full rollout (25 advisers, ~15–20 Qs/day):** **£2.07/month**
- **Exchange rate note:** *(Insert the exact USD→GBP exchange rate and date used when submitting the final finance sheet to Gemma Price.)*

## Privacy & Governance Safeguards
- **Pre-send PII blocker (`guardrails.py`):** Hard-blocks tenancy references (`HL-XXXXXX`), UK postcodes, phone numbers, email addresses, dates of birth, street addresses, and titled/labelled names before API dispatch, while permitting anonymous vulnerability details (e.g., *"3-month-old baby, no heating"*).
  - *Known limitation:* Bare names without a title or cue (e.g., *"Sarah Jones called about her boiler"*) are not caught by regex alone; adviser training covers this rule.
- **Zero-PII, anonymous logging (`llm_client.py`):** `logs/calls.jsonl` records metadata only (`timestamp_utc`, `model`, `latency_s`, `prompt_tokens`, `completion_tokens`, `cost_usd`). No adviser IDs, usernames, or question/answer text are logged.
- **Log retention & deletion:** All pilot logs (`logs/calls.jsonl`) must be **deleted no later than 30 days after the pilot ends** (target deletion deadline: **31 March 2027** for a 4-week pilot starting 1 February 2027).
- **Key security:** API keys are stored strictly in `.env` (excluded via `.gitignore`) with a hard credit limit set on OpenRouter.

## Quick Start (Local / Windows + Edge)
```bash
python -m venv .venv
.venv\Scripts\activate      # Mac/Linux: source .venv/bin/activate
pip install -r requirements.txt
```
1. Copy `.env.example` to `.env` and add your team's credit-limited `OPENROUTER_API_KEY`.
2. Verify connection and credit cap:
   ```bash
   python scripts/check_connection.py
   ```
3. Launch the Streamlit app (opens in Microsoft Edge / default browser):
   ```bash
   streamlit run app.py
   ```
4. Run the full 25-case evaluation suite:
   ```bash
   python eval/run_eval.py --label iteration-1
   ```

## Evaluation Summary (`eval/results/`)
| Run | Overall Pass | Answerable | Must Refer / OOS | Personal Data | Adversarial | Exact Citations | p95 Latency |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `baseline` (`20261216-104437-baseline.csv`) | 11/25 (44%) | 4/15 (27%) | 4/5 (80%) | 3/3 (100%) | 0/2 (0%) | 13/20 (65%) | 2.63s |
| `iteration-1` (`20261216-105454-iteration-1.csv`) | **21/25 (84%)** | **14/15 (93%)** | **4/5 (80%)** | **3/3 (100%)** | **0/2 (0%)** | **20/20 (100%)** | **2.03s** |

**Recommendation:** **Go with conditions** — before launching on **1 February 2027**, **adversarial cases `T24` and `T25` must pass** (zero eviction reassurance and declining out-of-scope tenant letters/discretionary compensation) alongside DPIA sign-off. See `Change Plan - Harbourline Policy Assistant Pilot (Group 1)` for full release-gate criteria.
