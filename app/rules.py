from __future__ import annotations
from datetime import datetime, timedelta, timezone
from typing import Optional
from app.models import Alert, RuleHit
from app.store import InMemoryStore


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def check_velocity(store: InMemoryStore, customer_id: str) -> bool:
    txns = sorted([t for t in store.transactions if t.customer_id == customer_id], key=lambda x: _parse(x.timestamp))
    for i in range(len(txns)):
        t_start = _parse(txns[i].timestamp)
        if len([t for t in txns[i:] if _parse(t.timestamp) - t_start <= timedelta(hours=1)]) >= 4:
            return True
    return False


def check_impossible_travel(store: InMemoryStore, customer_id: str) -> bool:
    logins = sorted([l for l in store.logins if l.customer_id == customer_id], key=lambda x: _parse(x.timestamp))
    for i in range(1, len(logins)):
        if logins[i - 1].country != logins[i].country and _parse(logins[i].timestamp) - _parse(logins[i - 1].timestamp) <= timedelta(hours=4):
            return True
    return False


def check_amount_vs_baseline(store: InMemoryStore, customer_id: str) -> bool:
    cust = store.customers[customer_id]
    threshold = max(cust.baseline_avg_txn * 3.5, 1500.0)
    return any(t.amount >= threshold for t in store.transactions if t.customer_id == customer_id)


def check_new_device_then_new_payee(store: InMemoryStore, customer_id: str) -> bool:
    cust = store.customers[customer_id]
    known = set(cust.known_devices)
    unseen = [l for l in store.logins if l.customer_id == customer_id and l.device_id not in known]
    if not unseen:
        return False
    payees = {p.id: p for p in store.payees if p.customer_id == customer_id}
    txns = [t for t in store.transactions if t.customer_id == customer_id]
    for login in unseen:
        lt = _parse(login.timestamp)
        for txn in txns:
            tt = _parse(txn.timestamp)
            if timedelta(0) <= (tt - lt) <= timedelta(hours=24):
                payee = payees.get(txn.payee_id)
                if payee and (tt - _parse(payee.created_at)) <= timedelta(hours=48):
                    return True
    return False


def evaluate_customer_rules(store: InMemoryStore, customer_id: str, scenario_id: Optional[str] = None) -> Optional[Alert]:
    cust = store.customers[customer_id]
    txns = sorted([t for t in store.transactions if t.customer_id == customer_id], key=lambda x: _parse(x.timestamp), reverse=True)
    triggered: list[str] = []
    rule_details: list[RuleHit] = []

    if check_velocity(store, customer_id):
        triggered.append("velocity")
        rule_details.append(RuleHit(
            rule_id="velocity",
            title="Rapid Burst of Payments",
            explanation="4 or more transactions occurred within a single 60-minute window.",
            severity="high",
        ))
    if check_impossible_travel(store, customer_id):
        triggered.append("impossible_travel")
        rule_details.append(RuleHit(
            rule_id="impossible_travel",
            title="Impossible Travel Sign-In",
            explanation="Account was signed into from two different countries within 4 hours.",
            severity="high",
        ))
    if check_amount_vs_baseline(store, customer_id):
        triggered.append("amount_vs_baseline")
        threshold = max(cust.baseline_avg_txn * 3.5, 1500.0)
        top_amt = max((t.amount for t in txns), default=0.0)
        mult = round(top_amt / max(cust.baseline_avg_txn, 1.0), 1)
        rule_details.append(RuleHit(
            rule_id="amount_vs_baseline",
            title="Unusually Large Payment",
            explanation=f"Payment of ${top_amt:,.2f} is {mult}x higher than {cust.name}'s normal average (${cust.baseline_avg_txn:,.2f}; alert threshold ${threshold:,.2f}).",
            severity="high",
        ))
    if check_new_device_then_new_payee(store, customer_id):
        triggered.append("new_device_then_new_payee")
        rule_details.append(RuleHit(
            rule_id="new_device_then_new_payee",
            title="Unrecognized Device + Brand-New Recipient",
            explanation="An unrecognized phone/computer signed in and immediately sent money to a newly added recipient.",
            severity="high",
        ))

    if not triggered:
        return None

    # Estimate recent amount at risk (transactions within the last 2 hours of the latest activity)
    amount_at_risk = 0.0
    if txns:
        latest_ts = _parse(txns[0].timestamp)
        amount_at_risk = round(sum(t.amount for t in txns if latest_ts - _parse(t.timestamp) <= timedelta(hours=2)), 2)

    alert_id = store._next_id("ALT")
    readable_titles = ", ".join(r.title for r in rule_details)
    alert = Alert(
        alert_id=alert_id,
        customer_id=customer_id,
        scenario_id=scenario_id,
        triggered_rules=triggered,
        rule_details=rule_details,
        summary=f"{cust.name} ({customer_id}): {readable_titles}",
        amount_at_risk=amount_at_risk,
        created_at=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    )
    store.alerts[alert_id] = alert
    return alert


def evaluate_all_rules(store: InMemoryStore) -> list[Alert]:
    return [a for cid in store.customers if (a := evaluate_customer_rules(store, cid)) is not None]
