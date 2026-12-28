---
name: traceguard
description: Build, test, demo, and deploy TraceGuard — a real-time AI fraud investigation and banking copilot powered by Gemini 4 Neon, FastAPI, Google Cloud Run, and Google Cloud BigQuery. Use when extending scenarios, running unit/E2E tests, querying BigQuery fraud analytics, or deploying updates to Cloud Run.
---

# TraceGuard Developer & Operations Skill

## Project Overview
- **Live Cloud Run URL:** `https://traceguard-229510199911.asia-south1.run.app`
- **Views:** `/` (Fraud Command Center & BigQuery Q&A), `/attacker` (Scenario Simulator), `/mobile` (iPhone Pro Max Banking App)
- **Model:** `gemini-4-neon` via `google-genai` SDK (`ThinkingConfig(thinking_level="LOW")`, parallel tool calling, Pydantic structured outputs)
- **GCP Project & Region:** `gemini-sprints26hyd-1326` · `asia-south1` (Cloud Run) · `US` (BigQuery dataset `traceguard_analytics.fraud_cases`)

## Core Architecture (3-Stage Defense Pipeline)
1. **Stage 1 — Instant Bank Rules (`app/rules.py`):** Deterministic `<1ms` rules (`velocity`, `impossible_travel`, `amount_vs_baseline`, `new_device_then_new_payee`). Newly flagged transactions start in `pending_review` (pre-settlement hold; Available Balance is not deducted).
2. **Stage 2 — Gemini 4 Neon Investigator (`app/agent.py`, `app/tools.py`):** Fans out 6 parallel read-only tools (`get_profile`, `get_logins`, `get_transactions`, `get_security_events`, `get_payee_info`, `find_linked_accounts`) and outputs structured `Case` JSON + Draft STR.
3. **Stage 3 — Deterministic Guardrails & BigQuery (`app/guardrails.py`, `app/bq_analytics.py`):**
   - Verifies 100% of cited record IDs exist in tool outputs (`evidence_grounding`).
   - Enforces customer scope isolation (`data_isolation`), bank policy alignment (`FP-101` / `FP-204`), and human-in-the-loop sign-off (`human_gate`).
   - Confirmed fraud transitions to `blocked_reversed` (`$0` customer balance loss); cleared legitimate spend transitions to `approved_settled`.
   - Completed cases stream to `gemini-sprints26hyd-1326.traceguard_analytics.fraud_cases`.

## 7 Verified Scenarios (`app/store.py`)
- **Fraud (Confirmed):** `account_takeover` (`Hold`), `sim_swap` (`Freeze`), `mule_ring` (`Link accounts`), `card_testing` (`Block card`), `impersonation_scam` (`Hold`)
- **Legitimate (Cleared):** `legit_traveller` (`No action`), `legit_big_purchase` (`No action`)

## Local Verification
```bash
# Fast offline unit tests (12 tests)
PYTHONPATH=. pytest tests -k "not live" -v

# Live Gemini 4 Neon E2E tests (requires GOOGLE_API_KEY)
GOOGLE_API_KEY="..." PYTHONPATH=. pytest tests/test_e2e_live.py -v
```

## Cloud Run Deployment Rule
Build locally with Docker and push to Artifact Registry (avoids Cloud Build IAM issues in restricted lab environments):
```bash
IMAGE="asia-south1-docker.pkg.dev/gemini-sprints26hyd-1326/cloud-run-source-deploy/traceguard:latest"
docker build -t "$IMAGE" .
docker push "$IMAGE"
gcloud run deploy traceguard \
  --image "$IMAGE" \
  --region asia-south1 \
  --project gemini-sprints26hyd-1326 \
  --no-invoker-iam-check --quiet
```

## Guardrail Rules for Any Future Changes
- Never execute account freezes autonomously without human analyst or customer confirmation.
- Never allow mutating SQL in `app/bq_analytics.py` (`_validate_readonly_sql` must remain enforced).
- Always keep blocked fraud excluded from `/api/customer/{customer_id}/insights` spending reports.
