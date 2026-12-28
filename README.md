# TraceGuard — Real-Time AI Fraud Investigation & Banking Copilot

**Live Demo (Google Cloud Run):** https://traceguard-229510199911.asia-south1.run.app  
- **Fraud Command Center (SOC & BigQuery Q&A):** https://traceguard-229510199911.asia-south1.run.app/
- **Live Scenario Simulator (5 Fraud Attacks + 2 Legitimate Tests):** https://traceguard-229510199911.asia-south1.run.app/attacker
- **Customer Banking App (iPhone Pro Max UI):** https://traceguard-229510199911.asia-south1.run.app/mobile

---

## Overview
**TraceGuard** is a real-time, human-in-the-loop **AI Fraud Investigation & Banking Copilot** powered by **Gemini 4 Neon** (`gemini-4-neon`), deployed on **Google Cloud Run**, and integrated with **Google Cloud BigQuery** (provisioned via **Google Cloud Data Agent Kit**).

It solves the retail banking trade-off between noisy rule engines (false positives on honest customers) and slow manual SOC investigations (~18 minutes per alert) through a transparent **3-Stage Defense Pipeline**:

1. **Stage 1 — Instant Deterministic Bank Rules (`<1ms`):** Flags unusual spend, velocity bursts, impossible travel, or new-device/new-payee combinations and places flagged transactions in a **pre-settlement hold (`pending_review`)** so customer balances are never deducted during review.
2. **Stage 2 — Gemini 4 Neon Parallel Investigator:** Fans out multi-source bank lookups (Profile & Travel Notice, Sign-Ins & Devices, Spending History, Security Logs, Recipient Details, Linked Mule Accounts) **in parallel waves** (`thinking_level="LOW"`) and produces a structured plain-English `Case` JSON brief.
3. **Stage 3 — Deterministic Guardrails, Human Sign-Off & BigQuery Warehouse:**
   - Independent code checks (`app/guardrails.py`) verify **100% of cited bank record IDs** against actual tool responses, enforce customer data isolation, validate bank policy compliance (`FP-101` / `FP-204`), and require human analyst or customer confirmation.
   - Confirmed fraud is reversed (`blocked_reversed`) with **\$0 customer balance loss**; legitimate activity settles automatically (`approved_settled`).
   - Completed cases stream into **Google Cloud BigQuery** (`traceguard_analytics.fraud_cases`) for 30-day executive reporting and **Gemini 4 Neon read-only NL-to-SQL** Q&A.

---

## Verified Live Scenarios (7/7 Passing)

| Scenario | Customer | Verdict | Recommended Action | Ledger Result |
|---|---|---|---|---|
| **Account Takeover** | Aarav Sharma (`CUST-001`) | Confirmed Fraud | `Hold` | \$14,500 wire reversed (\$0 lost) |
| **SIM Swap Attack** | Priya Nair (`CUST-002`) | Confirmed Fraud | `Freeze` | 4 crypto transfers (\$9,000) reversed (\$0 lost) |
| **Money Mule Ring** | Marcus Vance (`CUST-003..006`) | Confirmed Fraud | `Link accounts` | Coordinated mule wires reversed across 4 accounts |
| **Card Testing Bot** | Liam O'Connor (`CUST-007`) | Confirmed Fraud | `Block card` | 6 escalating charges (\$270.48) reversed (\$0 lost) |
| **Remote-Access Scam** | Robert Miller (`CUST-009`) | Confirmed Fraud | `Hold` | AnyDesk screen-share caught; \$8,900 wire reversed |
| **Tokyo Business Trip** | Meera Krishnan (`CUST-008`) | Cleared (Safe) | `No action` | Travel notice + known phone verified; \$3,400 paid |
| **Large Trusted Payment** | Hannah Brooks (`CUST-010`) | Cleared (Safe) | `No action` | 90-day trusted payee verified; \$6,800 paid |

---

## Customer Mobile App (`/mobile` — iPhone Pro Max `430×932`)
- **Accounts:** Live Available Balance, pre-settlement hold / fraud-protected badges, animated iOS push alerts with **Recommended Action** and scam-override warnings, and categorized Recent Activity.
- **Reports:** 60-day Payment Segregation across *Food & Dining*, *Groceries*, *Utilities*, *Travel & Transit*, and *Subscriptions* (excluding blocked fraud).
- **AI Coach (Gemini 4 Neon):** On-demand personal savings advisor estimating monthly savings (`\$XXX/mo`), financial health score, and 3 concrete 1-tap recommended actions.
- **Security:** TraceGuard AI Shield status, registered devices, active travel notice, and total fraud protected.

---

## Running Locally

```bash
pip install -r requirements.txt
export GOOGLE_API_KEY="your-gemini-api-key"
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

Run unit tests:
```bash
PYTHONPATH=. pytest tests -k "not live" -v
```

---

## Architecture & Stack
- **Model & SDK:** `gemini-4-neon` via `google-genai` (parallel tool calling, `ThinkingConfig(thinking_level="LOW")`, Pydantic structured outputs)
- **Backend:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, SSE
- **Cloud & Data:** Google Cloud Run (`asia-south1`), Artifact Registry, Google Cloud BigQuery (`traceguard_analytics.fraud_cases`) via Google Cloud Data Agent Kit
