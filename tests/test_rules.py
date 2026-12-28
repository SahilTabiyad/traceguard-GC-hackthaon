from app.rules import check_amount_vs_baseline, check_impossible_travel, check_new_device_then_new_payee, check_velocity, evaluate_all_rules
from app.store import InMemoryStore

def test_baseline_raises_zero_alerts():
    assert evaluate_all_rules(InMemoryStore()) == []

def test_velocity_rule():
    s = InMemoryStore(); assert not check_velocity(s, "CUST-007")
    s.inject_scenario("card_testing"); assert check_velocity(s, "CUST-007")

def test_impossible_travel_rule():
    s = InMemoryStore(); assert not check_impossible_travel(s, "CUST-001")
    s.inject_scenario("account_takeover"); assert check_impossible_travel(s, "CUST-001")

def test_amount_vs_baseline_rule():
    s = InMemoryStore(); assert not check_amount_vs_baseline(s, "CUST-008")
    s.inject_scenario("legit_traveller"); assert check_amount_vs_baseline(s, "CUST-008")

def test_new_device_then_new_payee_rule():
    s = InMemoryStore(); assert not check_new_device_then_new_payee(s, "CUST-001")
    s.inject_scenario("account_takeover"); assert check_new_device_then_new_payee(s, "CUST-001")
