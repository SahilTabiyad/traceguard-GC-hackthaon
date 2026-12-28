# TraceGuard

![TraceGuard — Real-Time AI Fraud Investigation & Banking Copilot](submission/traceguard_kaggle_thumbnail.png)

**Real-Time AI Fraud Investigation & Banking Copilot** · *Gemini 4 Sprint — Hyderabad Edition*  
*Developed by **Sahil Tabiyad** (`@SahilTabiyad`)*

- **Live Deployed App (Google Cloud Run):** https://traceguard-229510199911.asia-south1.run.app
  - **Fraud Command Center (SOC & BigQuery Analytics):** https://traceguard-229510199911.asia-south1.run.app/
  - **Live Scenario Simulator (5 Fraud Attacks + 2 Legitimate Tests):** https://traceguard-229510199911.asia-south1.run.app/attacker
  - **Customer Banking App (iPhone Pro Max UI):** https://traceguard-229510199911.asia-south1.run.app/mobile
- **YouTube Demo Video:** https://youtu.be/EJmZjhEuXW8
- **8-Slide Judging Panel Presentation Deck (PDF):** [submission/traceguard_panel_deck.pdf](submission/traceguard_panel_deck.pdf)
- **Narrated Live Demo Video (MP4 Download):** [submission/traceguard_kaggle_demo.mp4](submission/traceguard_kaggle_demo.mp4)

> **Note:** Built with `gemini-4-neon` (`ThinkingConfig(thinking_level="LOW")`), FastAPI, Google Cloud Run (`asia-south1`), and Google Cloud BigQuery (`traceguard_analytics.fraud_cases`, provisioned via Google Cloud Data Agent Kit).

---

## Problem Statement

Modern retail banks face a severe operational trade-off in real-time fraud defense:

- **Blunt rule engines trigger massive false positives:** Static threshold checks (unusual spend, velocity bursts, cross-country logins) fire in milliseconds, but routinely block honest customers such as business travellers or annual utility prepayments.
- **Manual SOC triage is too slow:** Investigating a single alert requires analysts to manually cross-reference 6 separate systems (customer profile, travel notices, device logins, spending history, security events, and linked payees), taking **15–25 minutes** — far too slow to stop an instant wire or SIM-swap drain before funds settle.
- **Black-box AI cannot be trusted in regulated banking:** Financial institutions cannot allow an LLM to autonomously freeze accounts without deterministic evidence verification, strict privacy scope enforcement, and a human-in-the-loop decision gate.
- **Disconnected executive visibility:** Fraud decisions often live in siloed operational queues instead of streaming into an auditable cloud warehouse for real-time executive analytics.

**TraceGuard** solves all four challenges by combining `<1ms` deterministic pre-settlement holds, parallel **Gemini 4 Neon** multi-source correlation, independent Python code guardrails, a real-time **iPhone Pro Max** customer confirmation & AI Money Coach experience, and live **Google Cloud BigQuery** natural-language SQL analytics.

---

## Architecture

![TraceGuard 3-Stage Architecture](submission/traceguard_architecture_visual.png)

```mermaid
flowchart LR
    A["Bank Telemetry<br/>(200 Customers · 5,000+ Events)"] --> B["Stage 1: Instant Bank Rules<br/>(&lt;1ms · Pre-Settlement Hold)"]
    B --> C["Stage 2: Gemini 4 Neon Investigator<br/>(Parallel Multi-Tool Waves · LOW Thinking)"]
    C --> T1["get_profile &amp; get_logins"]
    C --> T2["get_transactions &amp; get_security_events"]
    C --> T3["get_payee_info &amp; find_linked_accounts"]
    T1 & T2 & T3 --> D["Structured Case JSON + Draft STR"]
    D --> E["Stage 3: Deterministic Code Guardrails<br/>(Zero-Hallucination · Scope · FP-101/FP-204)"]
    E --> F["Human Decision Gate<br/>(SOC Analyst OR Mobile App · $0 Loss Hold)"]
    E --> G["Google Cloud BigQuery<br/>(traceguard_analytics.fraud_cases)"]
    G --> H["Executive NL-to-SQL Q&amp;A<br/>(Gemini 4 Neon Read-Only GoogleSQL)"]
```

### Separation of Responsibilities
1. **Deterministic Bank Rules (`app/rules.py`):** Instant `<1ms` detection with zero AI cost. Places flagged transactions into `pending_review` (pre-settlement hold) so customer balances never drop during investigation.
2. **Gemini 4 Neon Parallel Investigator (`app/agent.py`):** Executes parallel tool waves across 6 bank data sources, correlates travel notices vs. attack signals (e.g., SIM swaps, 2FA resets, AnyDesk screen-sharing, mule rings), and outputs structured plain-English `Case` JSON.
3. **Deterministic AI Guardrails (`app/guardrails.py`):** Independent Python code verifies **100% of cited bank record IDs** against live tool responses, checks customer privacy boundaries, enforces bank policy compliance (`FP-101` / `FP-204`), and requires human/customer confirmation.
4. **Cloud Analytics & Consumer Value (`app/bq_analytics.py`, `/mobile`):** Streams every completed case to Google Cloud BigQuery for read-only NL-to-SQL executive Q&A, while delivering Payment Segregation Reports and an on-demand **Gemini 4 Neon AI Money Coach** inside the customer mobile app.

---

## Technology Stack

- **AI Model & SDK:** `gemini-4-neon` via `google-genai` SDK (parallel function calling, `ThinkingConfig(thinking_level="LOW")`, Pydantic structured JSON schemas)
- **Backend & Streaming:** Python 3.12, FastAPI, Uvicorn, Pydantic v2, Server-Sent Events (SSE)
- **Frontend:** Responsive single-file HTML/CSS/JS workspace with 3 connected live surfaces (`/`, `/attacker`, `/mobile` iPhone Pro Max `430×932` viewport)
- **Cloud & Data Warehouse:** Google Cloud Run (`asia-south1`), Google Artifact Registry, **Google Cloud BigQuery** (`gemini-sprints26hyd-1326.traceguard_analytics.fraud_cases`, provisioned via **Google Cloud Data Agent Kit**)
- **Testing:** `pytest` + `httpx` (12 automated unit tests + 7 live Cloud Run end-to-end scenario tests)

---

## Developer Tools, Plugins & Agent Skills

### 1. Gemini 4 Neon Runtime Function Tools (`app/tools.py`)
These 6 read-only banking tools are declared to `gemini-4-neon` (`thinking_level="LOW"`) and executed in parallel waves via `asyncio.gather`:

| Tool Name | Arguments | Purpose |
|---|---|---|
| `get_profile` | `customer_id` | Retrieves customer profile, home country, known trusted devices, baseline spend, and registered travel flag |
| `get_logins` | `customer_id`, `limit` | Fetches recent sign-in timestamps, device IDs, countries, IP addresses, and auth methods (e.g., `sms_otp`) |
| `get_transactions` | `customer_id`, `limit` | Fetches recent transactions with amounts, channels, categories, payee IDs, and settlement statuses |
| `get_security_events` | `customer_id`, `limit` | Fetches critical security telemetry (`password_reset`, `mfa_reset`, `sim_change`, `remote_access_detected`) |
| `get_payee_info` | `customer_id`, `payee_id` | Checks recipient account metadata, country, and creation age (e.g., newly created offshore account vs. 90-day utility) |
| `find_linked_accounts` | `payee_id` | Cross-references all customer accounts that transacted with a shared beneficiary to uncover money mule rings |

### 2. Antigravity Plugins, MCP Servers & Skills Used
| Plugin / Skill | Category | How It Was Used in TraceGuard |
|---|---|---|
| **Google Cloud Data Agent Kit (`dak`)** | MCP Server (`dak-bigquery`, `dak-data-agent-kit`) | Resolved active GCP connection (`get_active_gcp_connection`) and provisioned & seeded `gemini-sprints26hyd-1326.traceguard_analytics.fraud_cases` directly via BigQuery MCP (`execute_sql`) |
| **Google Cloud Developer (`gcloud` skill)** | CLI Guardrails Skill | Validated leaf-level `gcloud run deploy` syntax and deployed Docker containers to Cloud Run (`asia-south1`) with `--no-invoker-iam-check` |
| **invideo (`invideo` plugin)** | MCP Video Studio | Created the invideo project, uploaded the live walkthrough MP4, added 23 synced captions (`V3`) + ambient music bed (`A2`), and exported 1080p video |
| **Verification & Media Toolchain** | Dev & QA Tools | `pytest` + `httpx` (12 unit tests + 7/7 live Cloud Run E2E tests), Docker + Artifact Registry, Playwright Chromium + `edge-tts` + `imageio-ffmpeg` |

---

## Detection Rules, Guardrails & Capabilities Matrix

| ID | Capability / Check | Layer | Purpose |
|---|---|---|---|
| **R&#8209;01** | `velocity` | Stage 1 · Rules | Flags 4+ transactions within a 60-minute window |
| **R&#8209;02** | `impossible_travel` | Stage 1 · Rules | Flags logins from two different countries within 4 hours |
| **R&#8209;03** | `amount_vs_baseline` | Stage 1 · Rules | Flags spend `>= max(3.5x customer baseline, $1,500)` |
| **R&#8209;04** | `new_device_then_new_payee` | Stage 1 · Rules | Flags unrecognized device login followed by transfer to a newly added payee |
| **G&#8209;01** | Zero-Hallucination Evidence Check | Stage 3 · Guardrails | Programmatically verifies 100% of cited `LOG-`, `TXN-`, `SEC-`, `PAY-` IDs exist in real tool outputs |
| **G&#8209;02** | Customer Privacy & Scope Boundary | Stage 3 · Guardrails | Ensures AI only queries authorized customer records (plus payee-level mule lookups) |
| **G&#8209;03** | Bank Fraud Policy Compliance | Stage 3 · Guardrails | Enforces `FP-101` (Cleared = `No action`) and `FP-204` (Confirmed = `Hold` / `Freeze` / `Block card` / `Link accounts`) |
| **G&#8209;04** | Human-in-the-Loop Decision Gate | Stage 3 · Guardrails | Blocks autonomous freezes; enforces `>= 80%` confidence bar & high-risk override scam warnings |
| **L&#8209;01** | Pre-Settlement Banking Ledger | Core Banking | Tracks `posted`, `pending_review`, `blocked_reversed` (`$0 lost`), and `approved_settled` |
| **C&#8209;01** | Payment Segregation & AI Money Coach | Customer Mobile | Categorizes spend (excluding blocked fraud) & uses Gemini 4 Neon for 1-tap monthly savings actions |
| **B&#8209;01** | BigQuery Audit Sink & NL-to-SQL | Cloud Analytics | Streams cases to BigQuery and validates read-only GoogleSQL generated by Gemini 4 Neon |

---

## Verified Live Scenarios (7/7 Passing on Cloud Run)

| # | Scenario | Customer | AI Verdict | Recommended Action | Guardrails | Banking Ledger Outcome |
|---|---|---|---|---|---|---|
| 1 | **Account Takeover** | Aarav Sharma (`CUST-001`) | `confirmed` | `Hold` | `passed` | `$14,500` offshore wire reversed · `$0` lost |
| 2 | **SIM Swap Attack** | Priya Nair (`CUST-002`) | `confirmed` | `Freeze` | `passed` | 4 crypto transfers (`$9,000`) reversed · `$0` lost |
| 3 | **Money Mule Ring** | Marcus Vance (`CUST-003..006`) | `confirmed` | `Link accounts` | `passed` | Coordinated mule wires reversed across 4 accounts |
| 4 | **Card Testing Bot** | Liam O'Connor (`CUST-007`) | `confirmed` | `Block card` | `passed` | 6 escalating card charges (`$270.48`) reversed · `$0` lost |
| 5 | **Remote-Access Scam** | Robert Miller (`CUST-009`) | `confirmed` | `Hold` | `passed` | AnyDesk screen-sharing caught · `$8,900` wire reversed |
| 6 | **Tokyo Business Trip** | Meera Krishnan (`CUST-008`) | `cleared` | `No action` | `passed` | Travel flag + known phone verified · `$3,400` paid |
| 7 | **Large Trusted Payment** | Hannah Brooks (`CUST-010`) | `cleared` | `No action` | `passed` | 90-day trusted utility verified · `$6,800` paid |

---

## Project Structure

```text
traceguard/
├── Dockerfile                        # Python 3.12-slim container serving Uvicorn on port 8080
├── requirements.txt                  # FastAPI, google-genai, google-cloud-bigquery, Pydantic, pytest
├── app/
│   ├── main.py                       # FastAPI routes, SSE stream, mobile APIs & BigQuery endpoints
│   ├── agent.py                      # Gemini 4 Neon parallel investigator & personal savings coach
│   ├── bq_analytics.py               # BigQuery audit sink, 30-day metrics & read-only NL-to-SQL
│   ├── guardrails.py                 # Deterministic 4-check post-AI audit engine
│   ├── models.py                     # Pydantic v2 schemas (Case, GuardrailReport, Ledger, Coach)
│   ├── rules.py                      # Stage 1 deterministic bank rule engine
│   ├── store.py                      # Seeded 200-customer / 5,000+ event store & 7 live scenarios
│   ├── tools.py                      # Tool registry & Gemini function declarations
│   └── templates/index.html          # Fraud Command Center (/), Simulator (/attacker) & Mobile (/mobile)
├── tests/
│   ├── test_api.py                   # API routes, UI views, guardrails & banking ledger balance tests
│   ├── test_rules.py                 # Baseline zero-alert & individual rule unit tests
│   ├── test_tools.py                 # Customer isolation & mule-ring tool unit tests
│   └── test_e2e_live.py              # Live Gemini 4 Neon end-to-end verdict tests
└── submission/
    ├── traceguard_kaggle_demo.mp4          # Narrated 3-minute V2 live demo video
    ├── traceguard_panel_deck.pdf           # 8-slide executive judging panel deck
    ├── traceguard_kaggle_thumbnail.png     # 2:1 Kaggle card hero banner
    └── traceguard_architecture_visual.png  # 16:9 architecture infographic
```

---

## Local Setup Instructions

### 1. Clone & Install Dependencies
```bash
git clone https://github.com/SahilTabiyad/traceguard-GC-hackthaon.git
cd traceguard-GC-hackthaon
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure Environment Variables
```bash
export GOOGLE_API_KEY="your-gemini-api-key"
export GCP_PROJECT="gemini-sprints26hyd-1326"   # Optional: enables live BigQuery audit sink & Q&A
```

### 3. Run the Application
```bash
uvicorn app.main:app --host 0.0.0.0 --port 8080
```
Open `http://localhost:8080/` (Fraud Command Center), `/attacker` (Scenario Simulator), and `/mobile` (Customer Banking App).

---

## Automated & Live Testing

### Run Unit Tests (Offline, Fast)
```bash
PYTHONPATH=. pytest tests -k "not live" -v
```
Verifies all 12 unit tests covering baseline zero-false-alert seeding, all 4 rules, customer isolation, guardrail hallucination detection, UI routes, and pre-settlement banking balance protection.

### Run Live Gemini 4 Neon E2E Tests
```bash
GOOGLE_API_KEY="your-key" PYTHONPATH=. pytest tests/test_e2e_live.py -v
```

---

## Google Cloud Run Deployment (`asia-south1`)

### 1. Build & Push Docker Image to Artifact Registry
```bash
IMAGE="asia-south1-docker.pkg.dev/gemini-sprints26hyd-1326/cloud-run-source-deploy/traceguard:latest"
docker build -t "$IMAGE" .
docker push "$IMAGE"
```

### 2. Deploy to Cloud Run
```bash
gcloud run deploy traceguard \
  --image "$IMAGE" \
  --region asia-south1 \
  --project gemini-sprints26hyd-1326 \
  --no-invoker-iam-check
```

---

## Security & Limitations

- **Read-Only BigQuery Guardrail:** `app/bq_analytics.py` strictly validates every Gemini-generated SQL query to begin with `SELECT` or `WITH`, blocks all mutating keywords (`DROP`, `DELETE`, `INSERT`, `UPDATE`, `ALTER`, `TRUNCATE`, `MERGE`, `CREATE`, `;`), and scopes queries solely to `traceguard_analytics.fraud_cases`.
- **Human-in-the-Loop Enforcement:** TraceGuard never autonomously executes permanent account freezes or fund releases; every high-impact action requires explicit SOC Analyst or Customer confirmation (with an override warning on high-risk alerts).
- **Seeded Demo Store:** Operational customer telemetry is intentionally seeded in memory (~200 customers, ~5,000 events) with a 1-click **Reset Demo** button for clean hackathon presentations, while completed investigation audits persist in Google Cloud BigQuery.
