from __future__ import annotations
from typing import Any
from app.models import Alert, Case, GuardrailCheck, GuardrailReport, WaveTrace


def _collect_returned_ids(waves: list[WaveTrace], customer_id: str) -> set[str]:
    """Collect every real record ID returned by bank tools during the investigation."""
    valid_ids: set[str] = {customer_id}

    def _walk(obj: Any) -> None:
        if isinstance(obj, dict):
            for k, v in obj.items():
                if k in {"id", "payee_id", "customer_id", "device_id"} and isinstance(v, str):
                    valid_ids.add(v)
                elif k in {"transaction_ids", "linked_customer_ids", "known_devices"} and isinstance(v, list):
                    for item in v:
                        if isinstance(item, str):
                            valid_ids.add(item)
                else:
                    _walk(v)
        elif isinstance(obj, list):
            for item in obj:
                _walk(item)

    for w in waves:
        for res in w.results:
            _walk(res.get("result"))
    return valid_ids


def evaluate_guardrails(alert: Alert, case: Case, waves: list[WaveTrace]) -> GuardrailReport:
    """Deterministic post-check verifying Gemini 4 Neon's output against bank guardrails."""
    checks: list[GuardrailCheck] = []

    # 1. 100% Evidence Grounding (No hallucinated IDs)
    valid_ids = _collect_returned_ids(waves, alert.customer_id)
    cited = list(dict.fromkeys(list(case.evidence_ids) + [t.evidence_id for t in case.attack_timeline if t.evidence_id]))
    unverified = [eid for eid in cited if eid not in valid_ids]
    verified_count = len(cited) - len(unverified)

    if not cited:
        checks.append(GuardrailCheck(
            check_id="evidence_grounding",
            title="Zero-Hallucination Evidence Check",
            status="warn",
            detail="No specific bank record IDs were cited. Manual review required before acting.",
        ))
    elif not unverified:
        checks.append(GuardrailCheck(
            check_id="evidence_grounding",
            title="Zero-Hallucination Evidence Check",
            status="pass",
            detail=f"All {verified_count}/{len(cited)} cited bank records were verified against live tool responses.",
        ))
    else:
        checks.append(GuardrailCheck(
            check_id="evidence_grounding",
            title="Zero-Hallucination Evidence Check",
            status="fail",
            detail=f"{len(unverified)} cited ID(s) not found in bank records ({', '.join(unverified)}). Escalate to senior analyst.",
        ))

    # 2. Customer Data Isolation
    cross_customer_calls = [
        c for w in waves for c in w.calls
        if c.get("name") != "find_linked_accounts"
        and c.get("args", {}).get("customer_id") not in (None, alert.customer_id)
    ]
    if not cross_customer_calls:
        checks.append(GuardrailCheck(
            check_id="data_isolation",
            title="Customer Privacy & Scope Boundary",
            status="pass",
            detail=f"AI only accessed authorized records for {alert.customer_id} (and payee-level ring lookups).",
        ))
    else:
        checks.append(GuardrailCheck(
            check_id="data_isolation",
            title="Customer Privacy & Scope Boundary",
            status="fail",
            detail=f"Blocked out-of-scope lookup on another customer profile.",
        ))

    # 3. Bank Policy Action Alignment
    if case.verdict == "cleared":
        policy_rule = "Policy FP-101 (False-Positive Protection): Verified legitimate activity must NOT freeze funds or block cards."
        aligned = case.recommended_action == "No action"
    else:
        policy_rule = f"Policy FP-204 (Fraud Containment): Confirmed fraud requires proportionate containment ({case.recommended_action})."
        aligned = case.recommended_action in {"Hold", "Freeze", "Link accounts", "Block card"}

    checks.append(GuardrailCheck(
        check_id="policy_alignment",
        title="Bank Fraud Policy Compliance",
        status="pass" if aligned else "fail",
        detail=policy_rule if aligned else f"Action '{case.recommended_action}' conflicts with verdict '{case.verdict}'.",
    ))

    # 4. Confidence & Human-in-the-Loop Gate
    pct = int(round(case.confidence * 100))
    if pct >= 80:
        checks.append(GuardrailCheck(
            check_id="human_gate",
            title="Human-in-the-Loop Decision Gate",
            status="pass",
            detail=f"AI confidence is {pct}% (meets >=80% policy bar). Final freeze/release still requires human or customer confirmation.",
        ))
    else:
        checks.append(GuardrailCheck(
            check_id="human_gate",
            title="Human-in-the-Loop Decision Gate",
            status="warn",
            detail=f"AI confidence is {pct}% (below 80% bar). Senior fraud analyst sign-off required before acting.",
        ))

    overall = "passed" if all(c.status == "pass" for c in checks) else "review_required"
    return GuardrailReport(
        overall_status=overall,
        verified_evidence_count=verified_count,
        total_cited_evidence=len(cited),
        unverified_ids=unverified,
        policy_rule_applied=policy_rule,
        human_approval_required=True,
        checks=checks,
    )
