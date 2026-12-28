from __future__ import annotations
import asyncio
from typing import Any
from google.genai import types
from app.store import InMemoryStore

def get_profile(store: InMemoryStore, customer_id: str) -> dict[str, Any]:
    cust = store.customers.get(customer_id)
    return cust.model_dump() if cust else {"error": f"Customer {customer_id} not found"}

def get_logins(store: InMemoryStore, customer_id: str, limit: int = 20) -> list[dict[str, Any]]:
    rows = sorted([l for l in store.logins if l.customer_id == customer_id], key=lambda x: x.timestamp, reverse=True)
    return [r.model_dump() for r in rows[:limit]]

def get_transactions(store: InMemoryStore, customer_id: str, limit: int = 30) -> list[dict[str, Any]]:
    rows = sorted([t for t in store.transactions if t.customer_id == customer_id], key=lambda x: x.timestamp, reverse=True)
    return [r.model_dump() for r in rows[:limit]]

def get_payee_info(store: InMemoryStore, customer_id: str, payee_id: str) -> dict[str, Any]:
    for p in store.payees:
        if p.customer_id == customer_id and p.id == payee_id:
            return p.model_dump()
    return {"error": f"Payee {payee_id} not found for customer {customer_id}"}

def find_linked_accounts(store: InMemoryStore, payee_id: str) -> dict[str, Any]:
    linked_txns = [t for t in store.transactions if t.payee_id == payee_id]
    return {
        "payee_id": payee_id,
        "linked_customer_ids": sorted({t.customer_id for t in linked_txns}),
        "transaction_count": len(linked_txns),
        "transaction_ids": [t.id for t in linked_txns],
        "total_amount": round(sum(t.amount for t in linked_txns), 2),
    }

def get_security_events(store: InMemoryStore, customer_id: str, limit: int = 20) -> list[dict[str, Any]]:
    rows = sorted([s for s in store.security_events if s.customer_id == customer_id], key=lambda x: x.timestamp, reverse=True)
    return [r.model_dump() for r in rows[:limit]]

TOOL_REGISTRY = {
    "get_profile": get_profile, "get_logins": get_logins, "get_transactions": get_transactions,
    "get_payee_info": get_payee_info, "find_linked_accounts": find_linked_accounts, "get_security_events": get_security_events,
}

async def execute_tool(store: InMemoryStore, name: str, args: dict[str, Any]) -> dict[str, Any]:
    fn = TOOL_REGISTRY.get(name)
    if not fn:
        return {"error": f"Unknown tool: {name}"}
    try:
        result = await asyncio.to_thread(fn, store, **args)
        return {"tool": name, "args": args, "result": result}
    except Exception as exc:
        return {"tool": name, "args": args, "error": str(exc)}

TOOL_DECLARATIONS = types.Tool(
    function_declarations=[
        types.FunctionDeclaration(name="get_profile", description="Get customer profile, known devices, baseline spend, and travel flag.", parameters=types.Schema(type="OBJECT", properties={"customer_id": types.Schema(type="STRING")}, required=["customer_id"])),
        types.FunctionDeclaration(name="get_logins", description="Get recent login records for a customer.", parameters=types.Schema(type="OBJECT", properties={"customer_id": types.Schema(type="STRING"), "limit": types.Schema(type="INTEGER")}, required=["customer_id"])),
        types.FunctionDeclaration(name="get_transactions", description="Get recent transactions for a customer.", parameters=types.Schema(type="OBJECT", properties={"customer_id": types.Schema(type="STRING"), "limit": types.Schema(type="INTEGER")}, required=["customer_id"])),
        types.FunctionDeclaration(name="get_payee_info", description="Get details about a specific payee belonging to a customer.", parameters=types.Schema(type="OBJECT", properties={"customer_id": types.Schema(type="STRING"), "payee_id": types.Schema(type="STRING")}, required=["customer_id", "payee_id"])),
        types.FunctionDeclaration(name="find_linked_accounts", description="Find all customer accounts that have transacted with a given payee_id.", parameters=types.Schema(type="OBJECT", properties={"payee_id": types.Schema(type="STRING")}, required=["payee_id"])),
        types.FunctionDeclaration(name="get_security_events", description="Get security events for a customer.", parameters=types.Schema(type="OBJECT", properties={"customer_id": types.Schema(type="STRING"), "limit": types.Schema(type="INTEGER")}, required=["customer_id"])),
    ]
)
