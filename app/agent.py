from __future__ import annotations
import asyncio, os, time
from typing import Any, AsyncGenerator, Optional
from google import genai
from google.genai import types
from app.bq_analytics import log_case_to_bigquery
from app.guardrails import evaluate_guardrails
from app.models import Alert, Case, CaseRecord, SavingsCoachReport, WaveTrace
from app.store import InMemoryStore
from app.tools import TOOL_DECLARATIONS, execute_tool

MODEL_NAME = "gemini-4-neon"
MAX_WAVES = 4
SYSTEM_PROMPT = """You are TraceGuard, an AI fraud investigator helping bank analysts make fast, clear, accurate decisions.
Write in plain, everyday English for non-technical bank staff and executives. Avoid developer jargon.

INVESTIGATION RULES:
1. Request all relevant tools in parallel in Wave 1: always check profile, logins, transactions, and security events.
2. If you see a suspicious, new, or high-value recipient/payee, call get_payee_info and find_linked_accounts in Wave 2.
3. Ground EVERY claim in exact record IDs returned by the tools (e.g. LOG-..., TXN-..., SEC-..., PAY-...). Never invent or guess an ID.

DECISION POLICY:
- CLEARED ("No action"):
  * Customer is abroad with large spend, BUT uses a KNOWN trusted device, has an active travel_flag, and has NO malicious security events -> verdict="cleared", recommended_action="No action", risk_score <= 20.
  * Customer makes a large payment from their KNOWN trusted device and home country to an existing long-standing trusted payee (created >30 days ago) with NO suspicious security events -> verdict="cleared", recommended_action="No action", risk_score <= 20.
- CONFIRMED FRAUD:
  * Account takeover (unrecognized device + foreign login + password/2FA reset + wire to new payee) -> verdict="confirmed", recommended_action="Hold", risk_score 90-99.
  * SIM swap (carrier SIM change + SMS OTP login on new device + rapid transfers) -> verdict="confirmed", recommended_action="Freeze", risk_score 90-99.
  * Mule ring (4+ customer accounts sending money to the same shared payee) -> verdict="confirmed", recommended_action="Link accounts", risk_score 88-98.
  * Card testing (rapid escalating small card charges to test stolen card) -> verdict="confirmed", recommended_action="Block card", risk_score 82-95.
  * Impersonation / Remote-access scam (screen-sharing / AnyDesk detected during banking session + wire to brand-new overseas recipient, even from customer's own device) -> verdict="confirmed", recommended_action="Hold", risk_score 88-97.

REQUIRED PLAIN-ENGLISH OUTPUT FIELDS:
- headline: One short, punchy plain-English sentence summarizing the finding (e.g. "Confirmed Account Takeover: Hacker reset 2FA from Russia and wired $14,500 offshore" or "Cleared: Verified Tokyo business trip on customer's own phone").
- plain_summary: 2-3 clear sentences explaining what happened so a bank manager can decide immediately.
- fraud_signals: Bullet list of red flags found (empty list if none).
- safe_signals: Bullet list of reassuring / legitimate signals found (e.g. "Used customer's own registered phone", "Pre-registered travel to Japan").
- decision_impact: One clear sentence stating what happens if the analyst approves this recommendation vs. leaves it alone."""


def get_genai_client() -> genai.Client:
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY environment variable is not set")
    return genai.Client(api_key=api_key)


def _extract_tokens(resp: Any) -> tuple[int, int, int]:
    u = getattr(resp, "usage_metadata", None)
    if not u:
        return 0, 0, 0
    inp = getattr(u, "prompt_token_count", 0) or 0
    out = getattr(u, "candidates_token_count", 0) or 0
    tot = getattr(u, "total_token_count", 0) or (inp + out)
    return inp, out, tot


async def investigate_alert_stream(store: InMemoryStore, alert: Alert, client: Optional[genai.Client] = None) -> AsyncGenerator[dict[str, Any], None]:
    t_start = time.perf_counter()
    client = client or get_genai_client()
    alert.status = "investigating"
    contents: list[types.Content] = [types.Content(role="user", parts=[types.Part.from_text(
        text=f"Investigate alert {alert.alert_id} for customer {alert.customer_id}. Triggered rules: {', '.join(alert.triggered_rules)}. Pull evidence in parallel."
    )])]
    waves: list[WaveTrace] = []
    in_tok = out_tok = tot_tok = 0

    for wave_num in range(1, MAX_WAVES + 1):
        resp = await client.aio.models.generate_content(
            model=MODEL_NAME, contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_PROMPT,
                tools=[TOOL_DECLARATIONS],
                thinking_config=types.ThinkingConfig(thinking_level="LOW"),
                automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            ),
        )
        i, o, t = _extract_tokens(resp)
        in_tok += i; out_tok += o; tot_tok += t
        fcs = resp.function_calls or []
        if not fcs:
            if resp.candidates and resp.candidates[0].content:
                contents.append(resp.candidates[0].content)
            break
        calls_meta = [{"name": fc.name, "args": dict(fc.args or {})} for fc in fcs]
        yield {"event": "wave_start", "data": {"wave": wave_num, "calls": calls_meta}}
        w_start = time.perf_counter()
        results = await asyncio.gather(*(execute_tool(store, c["name"], c["args"]) for c in calls_meta))
        wave_trace = WaveTrace(wave=wave_num, calls=calls_meta, results=list(results), duration_ms=int((time.perf_counter() - w_start) * 1000))
        waves.append(wave_trace)
        yield {"event": "wave_result", "data": wave_trace.model_dump()}
        contents.append(resp.candidates[0].content)
        contents.append(types.Content(role="user", parts=[
            types.Part.from_function_response(name=r["tool"], response={"output": r.get("result", r.get("error"))})
            for r in results
        ]))

    contents.append(types.Content(role="user", parts=[types.Part.from_text(
        text="Produce the final structured Case JSON based strictly on the tool results above. Use clear, non-technical English and cite exact record IDs."
    )]))
    final_resp = await client.aio.models.generate_content(
        model=MODEL_NAME, contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            thinking_config=types.ThinkingConfig(thinking_level="LOW"),
            response_mime_type="application/json",
            response_schema=Case,
        ),
    )
    i, o, t = _extract_tokens(final_resp)
    in_tok += i; out_tok += o; tot_tok += t

    case_obj = Case.model_validate_json(final_resp.text)
    guardrails = evaluate_guardrails(alert, case_obj, waves)
    case_id = store._next_id("CASE")
    record = CaseRecord(
        case_id=case_id,
        alert_id=alert.alert_id,
        customer_id=alert.customer_id,
        scenario_id=alert.scenario_id,
        case=case_obj,
        guardrails=guardrails,
        model_used=MODEL_NAME,
        amount_at_risk=alert.amount_at_risk if case_obj.verdict == "confirmed" else 0.0,
        estimated_manual_minutes=18,
        waves=waves,
        latency_ms=int((time.perf_counter() - t_start) * 1000),
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=tot_tok,
    )
    store.cases[case_id] = record
    alert.case_id = case_id
    alert.status = "closed"
    if case_obj.verdict == "cleared":
        store.set_pending_txns_status(alert.customer_id, "approved_settled", alert.scenario_id)
    await log_case_to_bigquery(record)
    yield {"event": "case_complete", "data": record.model_dump()}


async def generate_savings_coach(customer_name: str, categories: list[dict[str, Any]], total_spend: float, client: Optional[genai.Client] = None) -> dict[str, Any]:
    t0 = time.perf_counter()
    client = client or get_genai_client()
    prompt = (
        f"You are TraceGuard Money Coach inside a retail banking app. Analyze {customer_name}'s recent 60-day legitimate spending "
        f"(Total: ${total_spend:,.2f}). Category breakdown: {categories}.\n"
        "Give warm, practical, non-technical advice on how to save more money each month.\n"
        "Return exactly 3 concrete recommended_actions targeting their highest discretionary categories "
        "(like Food & Dining, Subscriptions, Utilities, or Groceries) with realistic estimated_monthly_savings in whole USD "
        "and a short button-ready action_label (e.g. 'Set Dining Cap', 'Trim Subscriptions', 'Auto-Save $200/mo')."
    )
    resp = await client.aio.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level="LOW"),
            response_mime_type="application/json",
            response_schema=SavingsCoachReport,
        ),
    )
    i, o, tot = _extract_tokens(resp)
    report = SavingsCoachReport.model_validate_json(resp.text)
    return {
        "report": report.model_dump(),
        "model_used": MODEL_NAME,
        "latency_ms": int((time.perf_counter() - t0) * 1000),
        "total_tokens": tot,
    }
