from __future__ import annotations
import asyncio, json
from collections import defaultdict
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from app.agent import generate_savings_coach, investigate_alert_stream
from app.bq_analytics import ask_bq_natural_language, get_bq_summary, log_case_to_bigquery
from app.models import CustomerResponseRequest, DecisionRequest
from app.rules import evaluate_customer_rules
from app.store import InMemoryStore

app = FastAPI(title="TraceGuard")
store = InMemoryStore()
alert_locks: dict[str, asyncio.Lock] = defaultdict(asyncio.Lock)
coach_cache: dict[str, dict] = {}
ip_investigations: dict[str, int] = defaultdict(int)
MAX_INVESTIGATIONS_PER_IP = 100
TEMPLATE_PATH = Path(__file__).parent / "templates" / "index.html"


@app.get("/health")
async def health():
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
async def index():
    return HTMLResponse(TEMPLATE_PATH.read_text(encoding="utf-8").replace("__INITIAL_VIEW__", "soc"))


@app.get("/attacker", response_class=HTMLResponse)
async def attacker_page():
    return HTMLResponse(TEMPLATE_PATH.read_text(encoding="utf-8").replace("__INITIAL_VIEW__", "attacker"))


@app.get("/mobile", response_class=HTMLResponse)
async def mobile_page():
    return HTMLResponse(TEMPLATE_PATH.read_text(encoding="utf-8").replace("__INITIAL_VIEW__", "mobile"))


@app.get("/api/alerts")
async def list_alerts():
    return {
        "alerts": [a.model_dump() for a in reversed(list(store.alerts.values()))],
        "cases": {k: v.model_dump() for k, v in store.cases.items()},
    }


@app.get("/api/customer/{customer_id}/view")
async def customer_view(customer_id: str):
    cust = store.customers.get(customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    txns = sorted([t for t in store.transactions if t.customer_id == customer_id], key=lambda x: x.timestamp, reverse=True)[:10]
    logins = sorted([l for l in store.logins if l.customer_id == customer_id], key=lambda x: x.timestamp, reverse=True)[:5]
    sec_events = sorted([s for s in store.security_events if s.customer_id == customer_id], key=lambda x: x.timestamp, reverse=True)[:5]
    alerts = [a.model_dump() for a in store.alerts.values() if a.customer_id == customer_id]
    cases = [c.model_dump() for c in store.cases.values() if c.customer_id == customer_id]
    latest_alert = list(store.alerts.values())[-1].model_dump() if store.alerts else None
    all_cust_txns = [t for t in store.transactions if t.customer_id == customer_id]
    settled_deductions = sum(t.amount for t in all_cust_txns if t.status == "approved_settled")
    pending_hold = round(sum(t.amount for t in all_cust_txns if t.status == "pending_review"), 2)
    blocked_amount = round(sum(t.amount for t in all_cust_txns if t.status == "blocked_reversed"), 2)
    balance = round(cust.starting_balance - settled_deductions, 2)
    return {
        "profile": cust.model_dump(),
        "balance": balance,
        "pending_hold": pending_hold,
        "blocked_amount": blocked_amount,
        "transactions": [t.model_dump() for t in txns],
        "recent_logins": [l.model_dump() for l in logins],
        "recent_security_events": [s.model_dump() for s in sec_events],
        "alerts": alerts,
        "cases": cases,
        "latest_global_alert": latest_alert,
    }


@app.post("/api/customer/respond")
async def customer_respond(body: CustomerResponseRequest):
    rec = store.cases.get(body.case_id) if body.case_id else None
    if not rec and body.alert_id:
        alert = store.alerts.get(body.alert_id)
        if not alert:
            raise HTTPException(status_code=404, detail="Alert not found")
        if alert.case_id and alert.case_id in store.cases:
            rec = store.cases[alert.case_id]
        else:
            alert.customer_response = body.response
            if body.response == "confirmed_fraud":
                store.set_pending_txns_status(alert.customer_id, "blocked_reversed", alert.scenario_id)
                alert.mock_action_taken = "Customer confirmed fraud — Funds held & transaction blocked ($0 lost)"
            else:
                store.set_pending_txns_status(alert.customer_id, "approved_settled", alert.scenario_id)
                alert.mock_action_taken = "Customer confirmed purchase was legitimate — Payment released"
            return alert.model_dump()
    if not rec:
        raise HTTPException(status_code=404, detail="Case not found")
    rec.customer_response = body.response
    if body.response == "confirmed_fraud":
        rec.human_decision = "approved"
        store.set_pending_txns_status(rec.customer_id, "blocked_reversed", rec.scenario_id)
        rec.mock_action_taken = f"Customer confirmed fraud — {rec.case.recommended_action} applied & funds protected ($0 lost)"
    else:
        rec.human_decision = "rejected"
        store.set_pending_txns_status(rec.customer_id, "approved_settled", rec.scenario_id)
        rec.mock_action_taken = "Customer confirmed purchase was legitimate — Payment released"
    return rec.model_dump()


@app.post("/api/scenarios/{scenario_id}")
async def inject_scenario(scenario_id: str):
    try:
        cid = store.inject_scenario(scenario_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    alert = evaluate_customer_rules(store, cid, scenario_id=scenario_id)
    if not alert:
        raise HTTPException(status_code=500, detail="Scenario did not trigger any rule")
    return alert.model_dump()


@app.get("/api/cases/{alert_id}/investigate")
async def investigate(alert_id: str, request: Request):
    alert = store.alerts.get(alert_id)
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")
    client_ip = request.client.host if request.client else "unknown"
    if ip_investigations[client_ip] >= MAX_INVESTIGATIONS_PER_IP:
        raise HTTPException(status_code=429, detail="Per-session investigation limit reached")
    lock = alert_locks[alert_id]

    async def event_generator():
        async with lock:
            ip_investigations[client_ip] += 1
            try:
                async for evt in investigate_alert_stream(store, alert):
                    yield f"event: {evt['event']}\ndata: {json.dumps(evt['data'])}\n\n"
            except Exception as exc:
                alert.status = "open"
                yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.post("/api/cases/{case_id}/decision")
async def record_decision(case_id: str, body: DecisionRequest):
    rec = store.cases.get(case_id)
    if not rec:
        raise HTTPException(status_code=404, detail="Case not found")
    rec.human_decision = body.decision
    if body.decision == "approved":
        if rec.case.verdict == "cleared":
            store.set_pending_txns_status(rec.customer_id, "approved_settled", rec.scenario_id)
            rec.mock_action_taken = "Analyst approved — No action taken (Legitimate payment settled)"
        else:
            store.set_pending_txns_status(rec.customer_id, "blocked_reversed", rec.scenario_id)
            rec.mock_action_taken = f"Analyst approved — {rec.case.recommended_action} executed & funds protected ($0 lost)"
    else:
        rec.mock_action_taken = "Analyst overrode AI — Escalated to Senior Fraud Team (Funds remain held pending review)"
    return rec.model_dump()


@app.get("/api/dashboard")
async def dashboard():
    cases = list(store.cases.values())
    return {
        "customers_seeded": len(store.customers),
        "events_seeded": len(store.logins) + len(store.transactions) + len(store.security_events),
        "total_alerts": len(store.alerts),
        "total_cases": len(cases),
        "confirmed": sum(1 for c in cases if c.case.verdict == "confirmed"),
        "cleared": sum(1 for c in cases if c.case.verdict == "cleared"),
        "amount_protected": round(sum(c.amount_at_risk for c in cases if c.case.verdict == "confirmed"), 2),
        "minutes_saved": sum(c.estimated_manual_minutes for c in cases),
        "avg_latency_ms": int(sum(c.latency_ms for c in cases) / len(cases)) if cases else 0,
        "total_input_tokens": sum(c.input_tokens for c in cases),
        "total_output_tokens": sum(c.output_tokens for c in cases),
        "total_tokens": sum(c.total_tokens for c in cases),
        "cases": [c.model_dump() for c in reversed(cases)],
    }


@app.get("/api/customer/{customer_id}/insights")
async def customer_insights(customer_id: str):
    cust = store.customers.get(customer_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Customer not found")
    txns = [t for t in store.transactions if t.customer_id == customer_id]
    legit_txns = [t for t in txns if t.status in ("posted", "approved_settled")]
    excluded_fraud = round(sum(t.amount for t in txns if t.status == "blocked_reversed"), 2)
    by_cat: dict[str, dict] = {}
    for t in legit_txns:
        entry = by_cat.setdefault(t.category, {"category": t.category, "amount": 0.0, "count": 0, "top_merchants": []})
        entry["amount"] = round(entry["amount"] + t.amount, 2)
        entry["count"] += 1
        if t.merchant_or_payee not in entry["top_merchants"] and len(entry["top_merchants"]) < 3:
            entry["top_merchants"].append(t.merchant_or_payee)
    total_spend = round(sum(e["amount"] for e in by_cat.values()), 2)
    categories = sorted(by_cat.values(), key=lambda x: x["amount"], reverse=True)
    for c in categories:
        c["percent"] = round((c["amount"] / total_spend) * 100, 1) if total_spend > 0 else 0.0
    return {
        "customer_id": customer_id,
        "customer_name": cust.name,
        "total_spend_60d": total_spend,
        "monthly_avg_spend": round(total_spend / 2.0, 2),
        "excluded_fraud_amount": excluded_fraud,
        "categories": categories,
        "ai_coach": coach_cache.get(customer_id),
    }


@app.post("/api/customer/{customer_id}/ai-coach")
async def customer_ai_coach(customer_id: str):
    data = await customer_insights(customer_id)
    result = await generate_savings_coach(data["customer_name"], data["categories"], data["total_spend_60d"])
    coach_cache[customer_id] = result
    return result


@app.get("/api/analytics/bigquery")
async def bigquery_summary():
    return await get_bq_summary()


@app.post("/api/analytics/ask")
async def bigquery_ask(payload: dict):
    question = str(payload.get("question", "")).strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question is required")
    try:
        return await ask_bq_natural_language(question)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.post("/api/reset")
async def reset_demo():
    store.reset()
    coach_cache.clear()
    ip_investigations.clear()
    return {"status": "reset", "customers": len(store.customers)}
