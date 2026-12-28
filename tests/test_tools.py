from app.store import InMemoryStore
from app.tools import find_linked_accounts, get_logins, get_payee_info, get_profile, get_security_events, get_transactions

def test_customer_isolation():
    s = InMemoryStore(); cid = "CUST-010"
    assert get_profile(s, cid)["customer_id"] == cid
    assert all(r["customer_id"] == cid for r in get_logins(s, cid))
    assert all(r["customer_id"] == cid for r in get_transactions(s, cid))
    assert all(r["customer_id"] == cid for r in get_security_events(s, cid))
    assert get_payee_info(s, cid, "PAY-010-HOME")["customer_id"] == cid
    assert "error" in get_payee_info(s, cid, "PAY-011-HOME")

def test_find_linked_accounts():
    s = InMemoryStore(); s.inject_scenario("mule_ring")
    res = find_linked_accounts(s, "PAY-MULE-RING")
    assert len(res["linked_customer_ids"]) >= 4
