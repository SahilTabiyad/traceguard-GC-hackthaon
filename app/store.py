from __future__ import annotations
import random
from datetime import datetime, timedelta, timezone
from app.models import Alert, CaseRecord, CustomerProfile, LoginEvent, PayeeInfo, SecurityEvent, Transaction

NOW = datetime(2026, 12, 28, 12, 0, 0, tzinfo=timezone.utc)

DEMO_NAMES = {
    1: "Aarav Sharma",
    2: "Priya Nair",
    3: "Marcus Vance",
    4: "Elena Rostova",
    5: "David Chen",
    6: "Sofia Patel",
    7: "Liam O'Connor",
    8: "Meera Krishnan",
    9: "Robert Miller",
    10: "Hannah Brooks",
}


BASELINE_MERCHANTS = [
    ("City Electric & Power", "Utilities", "ach"),
    ("Uber Eats Delivery", "Food & Dining", "card"),
    ("Whole Foods Market", "Groceries", "card"),
    ("FiberNet High-Speed", "Utilities", "ach"),
    ("Blue Bottle Coffee & Bistro", "Food & Dining", "card"),
    ("CloudStream + Music Bundle", "Subscriptions", "card"),
    ("Trader Joe's Groceries", "Groceries", "card"),
    ("Bistro Verde Dining", "Food & Dining", "card"),
    ("Metro Water Utility", "Utilities", "ach"),
    ("Uber City Rides", "Travel & Transit", "card"),
    ("Prime Digital & Retail", "Subscriptions", "card"),
    ("Sweetgreen Lunch", "Food & Dining", "card"),
    ("FreshMart Organic", "Groceries", "card"),
    ("Express Rail Pass", "Travel & Transit", "card"),
]


def _iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


class InMemoryStore:
    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.customers: dict[str, CustomerProfile] = {}
        self.logins: list[LoginEvent] = []
        self.security_events: list[SecurityEvent] = []
        self.payees: list[PayeeInfo] = []
        self.transactions: list[Transaction] = []
        self.alerts: dict[str, Alert] = {}
        self.cases: dict[str, CaseRecord] = {}
        self._seq = 10000
        self._seed_baseline()

    def _next_id(self, prefix: str) -> str:
        self._seq += 1
        return f"{prefix}-{self._seq}"

    def _seed_baseline(self) -> None:
        rng = random.Random(42)
        countries = ["UK", "US", "UK", "CA", "DE", "IN", "SG"]
        for i in range(1, 201):
            cid = f"CUST-{i:03d}"
            home = "US" if i == 1 else countries[i % len(countries)]
            dev = f"DEV-{i:03d}-A"
            baseline = round(rng.uniform(150.0, 600.0), 2)
            self.customers[cid] = CustomerProfile(
                customer_id=cid,
                name=DEMO_NAMES.get(i, f"Customer {i:03d}"),
                home_country=home,
                known_devices=[dev],
                baseline_avg_txn=baseline,
                starting_balance=round(rng.uniform(28500.0, 48500.0), 2) if i != 1 else 41205.12,
            )
            payee_id = f"PAY-{i:03d}-HOME"
            self.payees.append(PayeeInfo(
                id=payee_id, customer_id=cid, name=f"Trusted Utility {i:03d}",
                account_number=f"ACCT-{i:06d}", created_at=_iso(NOW - timedelta(days=90)), country=home,
            ))
            for j in range(10):
                ts = NOW - timedelta(days=55 - j * 5, hours=rng.randint(1, 8))
                self.logins.append(LoginEvent(
                    id=f"LOG-{i:03d}-{j:02d}", customer_id=cid, timestamp=_iso(ts),
                    device_id=dev, country=home, ip_address=f"10.{i % 250}.{j}.12",
                ))
            for j in range(14):
                ts = NOW - timedelta(days=58 - j * 4, hours=rng.randint(1, 6))
                amt = round(baseline * rng.uniform(0.7, 1.3), 2)
                merch, cat, chan = BASELINE_MERCHANTS[j % len(BASELINE_MERCHANTS)]
                self.transactions.append(Transaction(
                    id=f"TXN-{i:03d}-{j:02d}", customer_id=cid, timestamp=_iso(ts),
                    amount=amt, payee_id=payee_id, merchant_or_payee=merch, channel=chan, category=cat,
                ))
            self.security_events.append(SecurityEvent(
                id=f"SEC-{i:03d}-00", customer_id=cid, timestamp=_iso(NOW - timedelta(days=30)),
                event_type="mfa_verified", details="Routine monthly security check passed",
            ))

    def set_pending_txns_status(self, customer_id: str, new_status: str, scenario_id: str | None = None) -> None:
        target_cids = {"CUST-003", "CUST-004", "CUST-005", "CUST-006"} if scenario_id == "mule_ring" else {customer_id}
        for t in self.transactions:
            if t.customer_id in target_cids and t.status == "pending_review":
                t.status = new_status

    def inject_scenario(self, scenario_id: str) -> str:
        t0 = NOW - timedelta(minutes=45)
        if scenario_id == "account_takeover":
            cid = "CUST-001"
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0 - timedelta(hours=1)), device_id="DEV-001-A", country="US", ip_address="10.1.1.12"))
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0), device_id="DEV-UNK-991", country="RU", ip_address="185.220.101.9"))
            self.security_events.append(SecurityEvent(id=self._next_id("SEC"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=3)), event_type="password_reset", details="Password reset completed from unrecognized device DEV-UNK-991"))
            self.security_events.append(SecurityEvent(id=self._next_id("SEC"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=5)), event_type="mfa_reset", details="2FA security token moved to unrecognized device DEV-UNK-991"))
            new_payee = self._next_id("PAY")
            self.payees.append(PayeeInfo(id=new_payee, customer_id=cid, name="Offshore Holdings LLC", account_number="ACCT-998877", created_at=_iso(t0 + timedelta(minutes=10)), country="CY"))
            self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=15)), amount=14500.00, payee_id=new_payee, merchant_or_payee="Offshore Holdings LLC", channel="wire", category="Transfers", status="pending_review"))
            return cid
        if scenario_id == "sim_swap":
            cid = "CUST-002"
            self.security_events.append(SecurityEvent(id=self._next_id("SEC"), customer_id=cid, timestamp=_iso(t0), event_type="sim_change", details="Mobile carrier reported SIM card swap on customer's phone number"))
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=4)), device_id="DEV-SIM-777", country="UK", ip_address="91.198.174.192", auth_method="sms_otp"))
            payee_id = self._next_id("PAY")
            self.payees.append(PayeeInfo(id=payee_id, customer_id=cid, name="FastCrypto Exchange", account_number="ACCT-554433", created_at=_iso(t0 + timedelta(minutes=6)), country="UK"))
            for idx, amt in enumerate([2100.0, 2200.0, 2300.0, 2400.0]):
                self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=8 + idx * 3)), amount=amt, payee_id=payee_id, merchant_or_payee="FastCrypto Exchange", channel="instant_transfer", status="pending_review"))
            return cid
        if scenario_id == "mule_ring":
            mule_payee_id = "PAY-MULE-RING"
            for idx, rcid in enumerate(["CUST-003", "CUST-004", "CUST-005", "CUST-006"]):
                self.payees.append(PayeeInfo(id=mule_payee_id, customer_id=rcid, name="Apex Logistics Beneficiary", account_number="ACCT-MULE-01", created_at=_iso(t0 - timedelta(hours=2)), country="CA"))
                self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=rcid, timestamp=_iso(t0 + timedelta(minutes=idx * 5)), amount=3200.00, payee_id=mule_payee_id, merchant_or_payee="Apex Logistics Beneficiary", channel="wire", status="pending_review"))
            self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id="CUST-003", timestamp=_iso(t0 + timedelta(minutes=25)), amount=12500.00, payee_id=mule_payee_id, merchant_or_payee="Apex Logistics Beneficiary (Forwarding Outbound)", channel="wire", status="pending_review"))
            return "CUST-003"
        if scenario_id == "card_testing":
            cid = "CUST-007"
            payee_id = self._next_id("PAY")
            self.payees.append(PayeeInfo(id=payee_id, customer_id=cid, name="Global Digital Goods", account_number="MERCH-8811", created_at=_iso(t0 - timedelta(days=5)), country="US"))
            for idx, amt in enumerate([1.00, 2.50, 5.00, 12.00, 49.99, 199.99]):
                self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=idx * 2)), amount=amt, payee_id=payee_id, merchant_or_payee="Global Digital Goods", channel="card", status="pending_review"))
            return cid
        if scenario_id == "legit_traveller":
            cid = "CUST-008"
            cust = self.customers[cid]
            cust.travel_flag = True
            cust.travel_country = "JP"
            cust.travel_note = "Customer pre-registered business trip to Tokyo, Japan (Dec 25 - Jan 5)"
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0 - timedelta(hours=2)), device_id=cust.known_devices[0], country=cust.home_country, ip_address="10.8.0.12"))
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0), device_id=cust.known_devices[0], country="JP", ip_address="203.0.113.45"))
            payee_id = self._next_id("PAY")
            self.payees.append(PayeeInfo(id=payee_id, customer_id=cid, name="Park Hyatt Tokyo", account_number="MERCH-JP-900", created_at=_iso(t0 - timedelta(days=20)), country="JP"))
            self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=10)), amount=3400.00, payee_id=payee_id, merchant_or_payee="Park Hyatt Tokyo", channel="card", category="Travel & Transit", status="pending_review"))
            return cid
        if scenario_id == "impersonation_scam":
            cid = "CUST-009"
            cust = self.customers[cid]
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0), device_id=cust.known_devices[0], country=cust.home_country, ip_address="10.9.1.12"))
            self.security_events.append(SecurityEvent(id=self._next_id("SEC"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=2)), event_type="remote_access_detected", details="Active screen-sharing / remote-control app (AnyDesk) detected during mobile banking session — high risk of impersonation scam"))
            new_payee = self._next_id("PAY")
            self.payees.append(PayeeInfo(id=new_payee, customer_id=cid, name="SafeVault Escrow Recovery", account_number="ACCT-SCAM-44", created_at=_iso(t0 + timedelta(minutes=6)), country="HK"))
            self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=9)), amount=8900.00, payee_id=new_payee, merchant_or_payee="SafeVault Escrow Recovery", channel="wire", status="pending_review"))
            return cid
        if scenario_id == "legit_big_purchase":
            cid = "CUST-010"
            cust = self.customers[cid]
            self.logins.append(LoginEvent(id=self._next_id("LOG"), customer_id=cid, timestamp=_iso(t0), device_id=cust.known_devices[0], country=cust.home_country, ip_address="10.10.0.12"))
            self.transactions.append(Transaction(id=self._next_id("TXN"), customer_id=cid, timestamp=_iso(t0 + timedelta(minutes=5)), amount=6800.00, payee_id="PAY-010-HOME", merchant_or_payee="City Electric & Power (Annual Prepayment)", channel="ach", category="Utilities", status="pending_review"))
            return cid
        raise ValueError(f"Unknown scenario: {scenario_id}")
