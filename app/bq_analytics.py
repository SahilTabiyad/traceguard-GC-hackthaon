from __future__ import annotations
import asyncio
import os
import re
from datetime import datetime, timezone
from typing import Any
from google import genai
from google.genai import types
from pydantic import BaseModel
from app.models import CaseRecord

BQ_PROJECT = os.environ.get("GCP_PROJECT", "gemini-sprints26hyd-1326")
BQ_DATASET = "traceguard_analytics"
BQ_TABLE = f"`{BQ_PROJECT}.{BQ_DATASET}.fraud_cases`"
MODEL_NAME = "gemini-4-neon"

FORBIDDEN_SQL = re.compile(r"\b(DROP|DELETE|INSERT|UPDATE|ALTER|TRUNCATE|MERGE|CREATE|GRANT|REVOKE|CALL|EXECUTE)\b", re.IGNORECASE)


class NLQueryPlan(BaseModel):
    sql: str
    explanation: str


def _get_bq_client():
    from google.cloud import bigquery
    return bigquery.Client(project=BQ_PROJECT)


def _insert_case_sync(rec: CaseRecord) -> bool:
    client = _get_bq_client()
    table_id = f"{BQ_PROJECT}.{BQ_DATASET}.fraud_cases"
    row = {
        "case_id": rec.case_id,
        "alert_id": rec.alert_id,
        "customer_id": rec.customer_id,
        "scenario_id": rec.scenario_id or "unknown",
        "verdict": rec.case.verdict,
        "risk_score": int(rec.case.risk_score or round(rec.case.confidence * 100)),
        "confidence": float(rec.case.confidence),
        "recommended_action": rec.case.recommended_action,
        "amount_at_risk": float(rec.amount_at_risk),
        "guardrails_passed": bool(rec.guardrails and rec.guardrails.overall_status == "passed"),
        "latency_ms": int(rec.latency_ms),
        "total_tokens": int(rec.total_tokens),
        "human_decision": rec.human_decision or "pending",
        "headline": rec.case.headline or rec.case.plain_summary or "",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    errors = client.insert_rows_json(table_id, [row])
    return not errors


async def log_case_to_bigquery(rec: CaseRecord) -> bool:
    try:
        return await asyncio.to_thread(_insert_case_sync, rec)
    except Exception:
        return False


def _query_summary_sync() -> dict[str, Any]:
    client = _get_bq_client()
    totals_sql = f"""
    SELECT
      COUNT(*) AS total_cases,
      COUNTIF(verdict = 'confirmed') AS confirmed_fraud,
      COUNTIF(verdict = 'cleared') AS false_alarms_cleared,
      ROUND(COALESCE(SUM(CASE WHEN verdict = 'confirmed' THEN amount_at_risk ELSE 0 END), 0), 2) AS total_protected_usd,
      ROUND(SAFE_DIVIDE(COUNTIF(guardrails_passed), COUNT(*)) * 100, 1) AS guardrail_pass_rate,
      CAST(ROUND(AVG(latency_ms)) AS INT64) AS avg_latency_ms
    FROM {BQ_TABLE}
    """
    by_sc_sql = f"""
    SELECT
      scenario_id,
      verdict,
      COUNT(*) AS case_count,
      ROUND(COALESCE(SUM(amount_at_risk), 0), 2) AS total_usd,
      CAST(ROUND(AVG(risk_score)) AS INT64) AS avg_risk
    FROM {BQ_TABLE}
    GROUP BY scenario_id, verdict
    ORDER BY total_usd DESC, case_count DESC
    """
    t_row = dict(next(iter(client.query(totals_sql).result())))
    sc_rows = [dict(r) for r in client.query(by_sc_sql).result()]
    return {
        "source": "bigquery",
        "table": f"{BQ_PROJECT}.{BQ_DATASET}.fraud_cases",
        "totals": t_row,
        "by_scenario": sc_rows,
    }


async def get_bq_summary() -> dict[str, Any]:
    try:
        return await asyncio.to_thread(_query_summary_sync)
    except Exception as exc:
        return {"source": "unavailable", "error": str(exc), "totals": {}, "by_scenario": []}


def _validate_readonly_sql(sql: str) -> str:
    cleaned = sql.strip().rstrip(";").strip()
    if not (cleaned.upper().startswith("SELECT") or cleaned.upper().startswith("WITH")):
        raise ValueError("Only read-only SELECT queries are permitted.")
    if ";" in cleaned or FORBIDDEN_SQL.search(cleaned):
        raise ValueError("Blocked unsafe SQL keyword by BigQuery guardrail.")
    if "fraud_cases" not in cleaned:
        raise ValueError("Query must target traceguard_analytics.fraud_cases.")
    return cleaned


def _run_readonly_sql_sync(sql: str) -> tuple[list[str], list[dict[str, Any]]]:
    client = _get_bq_client()
    job = client.query(sql)
    res = job.result()
    cols = [f.name for f in res.schema]
    rows: list[dict[str, Any]] = []
    for row in res:
        item = {}
        for c in cols:
            val = row[c]
            item[c] = val.isoformat() if hasattr(val, "isoformat") else val
        rows.append(item)
        if len(rows) >= 25:
            break
    return cols, rows


async def ask_bq_natural_language(question: str) -> dict[str, Any]:
    api_key = os.environ.get("GOOGLE_API_KEY")
    if not api_key:
        raise RuntimeError("GOOGLE_API_KEY is not set")
    gclient = genai.Client(api_key=api_key)
    prompt = f"""You are a BigQuery SQL assistant for TraceGuard bank fraud analytics.
Translate the user's plain-English question into a single safe, read-only GoogleSQL SELECT query on table {BQ_TABLE}.
Columns:
- case_id (STRING), alert_id (STRING), customer_id (STRING)
- scenario_id (STRING: 'account_takeover', 'sim_swap', 'mule_ring', 'card_testing', 'impersonation_scam', 'legit_traveller', 'legit_big_purchase')
- verdict (STRING: 'confirmed' or 'cleared')
- risk_score (INT64), confidence (FLOAT64), recommended_action (STRING), amount_at_risk (FLOAT64)
- guardrails_passed (BOOL), latency_ms (INT64), total_tokens (INT64), human_decision (STRING), headline (STRING), created_at (TIMESTAMP)

Rules:
- Read-only SELECT only. Always LIMIT 20 max.
- Round dollar amounts to 2 decimals.
- Also provide a 1-sentence plain-English explanation of what the query measures.

User question: {question}"""

    resp = await gclient.aio.models.generate_content(
        model=MODEL_NAME,
        contents=prompt,
        config=types.GenerateContentConfig(
            thinking_config=types.ThinkingConfig(thinking_level="LOW"),
            response_mime_type="application/json",
            response_schema=NLQueryPlan,
        ),
    )
    plan = NLQueryPlan.model_validate_json(resp.text)
    safe_sql = _validate_readonly_sql(plan.sql)
    cols, rows = await asyncio.to_thread(_run_readonly_sql_sync, safe_sql)
    return {
        "question": question,
        "sql": safe_sql,
        "explanation": plan.explanation,
        "columns": cols,
        "rows": rows,
        "row_count": len(rows),
        "table": f"{BQ_PROJECT}.{BQ_DATASET}.fraud_cases",
    }
