import asyncio, os, pytest
from app.agent import investigate_alert_stream
from app.rules import evaluate_customer_rules
from app.store import InMemoryStore

SCENARIOS = [
    ("account_takeover", "confirmed"), ("sim_swap", "confirmed"),
    ("mule_ring", "confirmed"), ("card_testing", "confirmed"), ("legit_traveller", "cleared"),
]

@pytest.mark.skipif(not os.environ.get("GOOGLE_API_KEY"), reason="GOOGLE_API_KEY not set")
@pytest.mark.parametrize("scenario_id,expected_verdict", SCENARIOS)
def test_live_gemini_verdict(scenario_id: str, expected_verdict: str):
    s = InMemoryStore(); cid = s.inject_scenario(scenario_id)
    alert = evaluate_customer_rules(s, cid, scenario_id=scenario_id)
    async def _run():
        final = None
        async for evt in investigate_alert_stream(s, alert):
            if evt["event"] == "case_complete": final = evt["data"]
        return final
    res = asyncio.run(_run())
    assert res["case"]["verdict"] == expected_verdict
