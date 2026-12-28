from unittest.mock import patch
from fastapi.testclient import TestClient
from app.main import app
from app.models import Case, CaseRecord, TimelineEntry

def test_inject_and_reset():
    c = TestClient(app)
    assert c.post("/api/scenarios/account_takeover").status_code == 200
    assert c.post("/api/reset").status_code == 200
    assert c.get("/api/alerts").json()["alerts"] == []

def test_investigate_mocked():
    c = TestClient(app); c.post("/api/reset")
    alert = c.post("/api/scenarios/sim_swap").json()
    rec = CaseRecord(case_id="CASE-999", alert_id=alert["alert_id"], customer_id=alert["customer_id"], scenario_id="sim_swap",
        case=Case(verdict="confirmed", confidence=0.96, attack_timeline=[TimelineEntry(timestamp="2026-12-28T11:15:00Z", summary="SIM swap", evidence_id="SEC-10001")],
                  evidence_ids=["SEC-10001"], recommended_action="Freeze", draft_str="Confirmed SIM swap."), waves=[], latency_ms=100)
    async def fake_stream(s, a):
        s.cases[rec.case_id] = rec
        yield {"event": "case_complete", "data": rec.model_dump()}
    with patch("app.main.investigate_alert_stream", side_effect=fake_stream):
        r = c.get(f"/api/cases/{alert['alert_id']}/investigate")
        assert r.status_code == 200 and "case_complete" in r.text
    assert c.post("/api/cases/CASE-999/decision", json={"decision": "approved"}).status_code == 200
    assert c.post("/api/customer/respond", json={"case_id": "CASE-999", "response": "confirmed_fraud"}).status_code == 200
    view = c.get(f"/api/customer/{alert['customer_id']}/view")
    assert view.status_code == 200 and len(view.json()["cases"]) == 1

def test_ui_routes():
    c = TestClient(app)
    for path, view in [("/", '"soc"'), ("/attacker", '"attacker"'), ("/mobile", '"mobile"')]:
        r = c.get(path)
        assert r.status_code == 200
        assert f'INITIAL_VIEW = {view}' in r.text

def test_new_scenarios_and_guardrails():
    from app.guardrails import evaluate_guardrails
    from app.models import WaveTrace
    from app.rules import evaluate_customer_rules
    from app.store import InMemoryStore

    s = InMemoryStore()
    for sc in ["impersonation_scam", "legit_big_purchase"]:
        cid = s.inject_scenario(sc)
        alert = evaluate_customer_rules(s, cid, scenario_id=sc)
        assert alert is not None and len(alert.rule_details) >= 1

    # Verify guardrail catches hallucinated evidence ID
    s2 = InMemoryStore()
    cid = s2.inject_scenario("account_takeover")
    alert = evaluate_customer_rules(s2, cid, scenario_id="account_takeover")
    fake_case = Case(
        verdict="confirmed", confidence=0.95, risk_score=95,
        attack_timeline=[TimelineEntry(timestamp="2026-12-28T11:15:00Z", summary="Test", evidence_id="FAKE-999")],
        evidence_ids=["FAKE-999"], recommended_action="Hold", draft_str="Test"
    )
    report = evaluate_guardrails(alert, fake_case, [WaveTrace(wave=1, calls=[{"name": "get_profile", "args": {"customer_id": cid}}], results=[{"tool": "get_profile", "result": {"customer_id": cid}}], duration_ms=5)])
    assert report.overall_status == "review_required"
    assert "FAKE-999" in report.unverified_ids

def test_banking_ledger_balance_protection():
    c = TestClient(app)
    c.post("/api/reset")
    before = c.get("/api/customer/CUST-001/view").json()["balance"]
    alert = c.post("/api/scenarios/account_takeover").json()
    during = c.get("/api/customer/CUST-001/view").json()
    # Wire is intercepted pre-settlement: balance NOT reduced, pending_hold == 14500
    assert during["balance"] == before
    assert during["pending_hold"] == 14500.0
    # Customer confirms fraud -> reversed, balance still 100% intact, blocked_amount == 14500
    c.post("/api/customer/respond", json={"alert_id": alert["alert_id"], "response": "confirmed_fraud"})
    after_block = c.get("/api/customer/CUST-001/view").json()
    assert after_block["balance"] == before
    assert after_block["pending_hold"] == 0.0
    assert after_block["blocked_amount"] == 14500.0

    # Legit traveller approved -> balance reduces cleanly by $3,400
    before_legit = c.get("/api/customer/CUST-008/view").json()["balance"]
    legit_alert = c.post("/api/scenarios/legit_traveller").json()
    c.post("/api/customer/respond", json={"alert_id": legit_alert["alert_id"], "response": "authorized_by_me"})
    after_legit = c.get("/api/customer/CUST-008/view").json()
    assert after_legit["balance"] == round(before_legit - 3400.0, 2)
