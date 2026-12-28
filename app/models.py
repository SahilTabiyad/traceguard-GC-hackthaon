from __future__ import annotations
from typing import Any, Literal, Optional
from pydantic import BaseModel, Field


class CustomerProfile(BaseModel):
    customer_id: str
    name: str
    home_country: str
    known_devices: list[str]
    baseline_avg_txn: float
    starting_balance: float = 41205.12
    travel_flag: bool = False
    travel_country: Optional[str] = None
    travel_note: Optional[str] = None


class LoginEvent(BaseModel):
    id: str
    customer_id: str
    timestamp: str
    device_id: str
    country: str
    ip_address: str
    auth_method: str = "password"


class SecurityEvent(BaseModel):
    id: str
    customer_id: str
    timestamp: str
    event_type: str
    details: str


class PayeeInfo(BaseModel):
    id: str
    customer_id: str
    name: str
    account_number: str
    created_at: str
    country: str


class Transaction(BaseModel):
    id: str
    customer_id: str
    timestamp: str
    amount: float
    payee_id: str
    merchant_or_payee: str
    channel: str
    category: str = "Utilities"
    status: Literal["posted", "pending_review", "blocked_reversed", "approved_settled"] = "posted"


class RuleHit(BaseModel):
    rule_id: str
    title: str
    explanation: str
    severity: Literal["high", "medium", "low"] = "high"


class Alert(BaseModel):
    alert_id: str
    customer_id: str
    scenario_id: Optional[str] = None
    triggered_rules: list[str]
    rule_details: list[RuleHit] = Field(default_factory=list)
    summary: str
    amount_at_risk: float = 0.0
    created_at: str
    status: str = "open"
    case_id: Optional[str] = None
    customer_response: Optional[Literal["confirmed_fraud", "authorized_by_me"]] = None
    mock_action_taken: Optional[str] = None


class TimelineEntry(BaseModel):
    timestamp: str
    summary: str
    evidence_id: str


class Case(BaseModel):
    verdict: Literal["confirmed", "cleared"]
    confidence: float
    risk_score: int = 0
    headline: str = ""
    plain_summary: str = ""
    fraud_signals: list[str] = Field(default_factory=list)
    safe_signals: list[str] = Field(default_factory=list)
    decision_impact: str = ""
    attack_timeline: list[TimelineEntry]
    evidence_ids: list[str]
    recommended_action: Literal["Hold", "Freeze", "Link accounts", "Block card", "No action"]
    draft_str: str


class GuardrailCheck(BaseModel):
    check_id: str
    title: str
    status: Literal["pass", "warn", "fail"]
    detail: str


class GuardrailReport(BaseModel):
    overall_status: Literal["passed", "review_required"]
    verified_evidence_count: int
    total_cited_evidence: int
    unverified_ids: list[str] = Field(default_factory=list)
    policy_rule_applied: str
    human_approval_required: bool = True
    checks: list[GuardrailCheck] = Field(default_factory=list)


class WaveTrace(BaseModel):
    wave: int
    calls: list[dict[str, Any]]
    results: list[dict[str, Any]]
    duration_ms: int


class CaseRecord(BaseModel):
    case_id: str
    alert_id: str
    customer_id: str
    scenario_id: Optional[str] = None
    case: Case
    guardrails: Optional[GuardrailReport] = None
    model_used: str = "gemini-4-neon"
    amount_at_risk: float = 0.0
    estimated_manual_minutes: int = 18
    waves: list[WaveTrace] = Field(default_factory=list)
    latency_ms: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    total_tokens: int = 0
    human_decision: Optional[Literal["approved", "rejected"]] = None
    customer_response: Optional[Literal["confirmed_fraud", "authorized_by_me"]] = None
    mock_action_taken: Optional[str] = None


class DecisionRequest(BaseModel):
    decision: Literal["approved", "rejected"]


class CustomerResponseRequest(BaseModel):
    case_id: Optional[str] = None
    alert_id: Optional[str] = None
    response: Literal["confirmed_fraud", "authorized_by_me"]


class SavingsAction(BaseModel):
    title: str
    category: str
    estimated_monthly_savings: int
    reason: str
    action_label: str


class SavingsCoachReport(BaseModel):
    headline: str
    monthly_savings_potential: int
    health_score: int
    top_insight: str
    recommended_actions: list[SavingsAction]
