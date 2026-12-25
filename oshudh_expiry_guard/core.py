# SPDX-License-Identifier: MIT
"""Oshudh Expiry Guard — offline batch-expiry and FEFO audit.

Reads a pharmacy's own batch stock list (CSV) and answers, per batch:
is it expired, inside the supplier-return window, or safe? Which batch
must sell first (FEFO)? Will it sell through before expiry at the
current monthly rate, and how much taka is stuck if it will not?

No network, no database, no patient data. Sample data is fictional.
"""
from __future__ import annotations

import calendar
import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date
from typing import Dict, Iterable, List, Optional

BANGLA_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")
DAYS_PER_MONTH = 30.44

ALIASES = {
    "sku": ("sku", "brand", "item", "product", "name", "medicine"),
    "generic": ("generic", "generic_name"),
    "batch": ("batch", "batch_no", "batch_number", "lot", "lot_no"),
    "expiry": ("expiry", "expiry_date", "exp", "exp_date", "expires"),
    "qty": ("qty", "quantity", "stock", "units", "strips"),
    "unit_cost": ("unit_cost", "cost", "purchase_price", "tp", "trade_price"),
    "mrp": ("mrp", "price", "selling_price"),
    "supplier": ("supplier", "distributor", "company", "vendor"),
    "received": ("received", "received_date", "purchase_date", "in_date"),
    "monthly_sales": ("monthly_sales", "sales_per_month", "monthly_sale"),
}


@dataclass(frozen=True)
class Policy:
    """Expiry windows in days. Defaults follow common BD pharmacy practice:
    warn 90 days ahead so a supplier return is still possible."""

    critical_days: int = 30
    return_days: int = 90
    watch_days: int = 180
    min_shelf_life_days: int = 180  # received with less than this = short-dated


@dataclass
class Batch:
    sku: str
    generic: str = ""
    batch: str = ""
    supplier: str = ""
    expiry: Optional[date] = None
    expiry_raw: str = ""
    qty: float = 0.0
    unit_cost: float = 0.0
    mrp: float = 0.0
    received: Optional[date] = None
    monthly_sales: Optional[float] = None


@dataclass
class BatchResult:
    sku: str
    generic: str
    batch: str
    supplier: str
    expiry: Optional[str]
    days_to_expiry: Optional[int]
    qty: float
    unit_cost: float
    value_at_cost: float
    verdict: str
    flags: List[str] = field(default_factory=list)
    fefo_rank: Optional[int] = None
    sell_first: bool = False
    projected_leftover: Optional[float] = None
    leftover_value: Optional[float] = None
    needed_monthly_sales: Optional[float] = None

    def to_dict(self) -> dict:
        return {
            "sku": self.sku, "generic": self.generic, "batch": self.batch,
            "supplier": self.supplier, "expiry": self.expiry,
            "days_to_expiry": self.days_to_expiry, "qty": _num(self.qty),
            "unit_cost": _num(self.unit_cost),
            "value_at_cost": _num(self.value_at_cost),
            "verdict": self.verdict, "flags": self.flags,
            "fefo_rank": self.fefo_rank, "sell_first": self.sell_first,
            "projected_leftover": _num(self.projected_leftover),
            "leftover_value": _num(self.leftover_value),
            "needed_monthly_sales": _num(self.needed_monthly_sales),
        }


def _num(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return int(value) if float(value).is_integer() else round(float(value), 2)


def normalize_digits(text: str) -> str:
    return (text or "").translate(BANGLA_DIGITS).strip()


def parse_date(raw: str) -> Optional[date]:
    """Parse YYYY-MM-DD, DD/MM/YYYY, DD-MM-YYYY, or MM/YYYY.

    A month/year expiry (how most medicine strips are printed) means the
    last day of that month. Bangla digits are accepted.
    """
    text = normalize_digits(raw)
    if not text:
        return None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", text)
    if m:
        return _safe_date(int(m[1]), int(m[2]), int(m[3]))
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})[/-](\d{4})", text)
    if m:
        return _safe_date(int(m[3]), int(m[2]), int(m[1]))
    m = re.fullmatch(r"(\d{1,2})[/-](\d{4})", text)
    if m:
        year, month = int(m[2]), int(m[1])
        if 1 <= month <= 12:
            return date(year, month, calendar.monthrange(year, month)[1])
        return None
    m = re.fullmatch(r"(\d{4})-(\d{1,2})", text)
    if m:
        year, month = int(m[1]), int(m[2])
        if 1 <= month <= 12:
            return date(year, month, calendar.monthrange(year, month)[1])
    return None


def _safe_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def parse_number(raw: str) -> float:
    text = normalize_digits(raw).replace(",", "").replace("৳", "").strip()
    if not text:
        return 0.0
    try:
        return float(text)
    except ValueError:
        return 0.0


def _pick(row: Dict[str, str], key: str) -> str:
    for alias in ALIASES[key]:
        if alias in row and row[alias] not in (None, ""):
            return str(row[alias]).strip()
    return ""


def read_batches(source) -> List[Batch]:
    """Read batches from a path or a text stream. Header names are flexible."""
    if hasattr(source, "read"):
        text = source.read()
    else:
        with open(source, encoding="utf-8-sig") as fh:
            text = fh.read()
    reader = csv.DictReader(io.StringIO(text))
    batches: List[Batch] = []
    for raw_row in reader:
        if not raw_row:
            continue
        row = {(k or "").strip().lower().replace(" ", "_"): (v or "")
               for k, v in raw_row.items() if k}
        sku = _pick(row, "sku")
        if not sku:
            continue
        sales_raw = _pick(row, "monthly_sales")
        batches.append(Batch(
            sku=sku,
            generic=_pick(row, "generic"),
            batch=_pick(row, "batch"),
            supplier=_pick(row, "supplier"),
            expiry=parse_date(_pick(row, "expiry")),
            expiry_raw=_pick(row, "expiry"),
            qty=parse_number(_pick(row, "qty")),
            unit_cost=parse_number(_pick(row, "unit_cost")),
            mrp=parse_number(_pick(row, "mrp")),
            received=parse_date(_pick(row, "received")),
            monthly_sales=parse_number(sales_raw) if sales_raw else None,
        ))
    return batches


def _verdict(days: Optional[int], policy: Policy) -> str:
    if days is None:
        return "NO_EXPIRY_DATE"
    if days < 0:
        return "EXPIRED_QUARANTINE"
    if days <= policy.critical_days:
        return "CRITICAL"
    if days <= policy.return_days:
        return "RETURN_WINDOW"
    if days <= policy.watch_days:
        return "WATCH"
    return "OK"


def audit(batches: Iterable[Batch], today: Optional[date] = None,
          policy: Optional[Policy] = None) -> List[BatchResult]:
    today = today or date.today()
    policy = policy or Policy()
    batches = list(batches)

    # Duplicate / conflicting batch detection per SKU.
    seen: Dict[tuple, List[Batch]] = {}
    for b in batches:
        if b.batch:
            seen.setdefault((b.sku.casefold(), b.batch.casefold()), []).append(b)

    results: List[BatchResult] = []
    for b in batches:
        days = (b.expiry - today).days if b.expiry else None
        flags: List[str] = []
        if not b.batch:
            flags.append("MISSING_BATCH")
        if b.qty <= 0:
            flags.append("ZERO_STOCK")
        group = seen.get((b.sku.casefold(), b.batch.casefold()), []) if b.batch else []
        if len(group) > 1:
            flags.append("DUPLICATE_BATCH")
            if len({x.expiry for x in group}) > 1:
                flags.append("BATCH_EXPIRY_CONFLICT")
        if b.received and b.expiry and (b.expiry - b.received).days < policy.min_shelf_life_days:
            flags.append("SHORT_DATED_RECEIPT")

        leftover = leftover_value = needed = None
        if days is not None and days < 0:
            leftover, leftover_value = b.qty, b.qty * b.unit_cost
        elif days is not None and b.monthly_sales is not None:
            sellable = b.monthly_sales * days / DAYS_PER_MONTH
            leftover = max(0.0, b.qty - sellable)
            leftover_value = leftover * b.unit_cost
            if days > 0:
                needed = b.qty * DAYS_PER_MONTH / days
            if leftover > 0:
                flags.append("WILL_NOT_SELL_THROUGH")

        results.append(BatchResult(
            sku=b.sku, generic=b.generic, batch=b.batch, supplier=b.supplier,
            expiry=b.expiry.isoformat() if b.expiry else None,
            days_to_expiry=days, qty=b.qty, unit_cost=b.unit_cost,
            value_at_cost=round(b.qty * b.unit_cost, 2),
            verdict=_verdict(days, policy), flags=flags,
            projected_leftover=leftover, leftover_value=leftover_value,
            needed_monthly_sales=needed,
        ))

    _apply_fefo(results)
    order = {"EXPIRED_QUARANTINE": 0, "NO_EXPIRY_DATE": 1, "CRITICAL": 2,
              "RETURN_WINDOW": 3, "WATCH": 4, "OK": 5}
    results.sort(key=lambda r: (order[r.verdict],
                                r.days_to_expiry if r.days_to_expiry is not None else 10**9,
                                -r.value_at_cost))
    return results


def _apply_fefo(results: List[BatchResult]) -> None:
    by_sku: Dict[str, List[BatchResult]] = {}
    for r in results:
        by_sku.setdefault(r.sku.casefold(), []).append(r)
    for group in by_sku.values():
        ranked = sorted(
            [r for r in group if r.expiry and r.verdict != "EXPIRED_QUARANTINE"],
            key=lambda r: (r.expiry, r.batch))
        for i, r in enumerate(ranked, start=1):
            r.fefo_rank = i
        for r in ranked:
            if r.qty > 0:
                r.sell_first = True
                break


def summarize(results: List[BatchResult]) -> dict:
    counts: Dict[str, int] = {}
    for r in results:
        counts[r.verdict] = counts.get(r.verdict, 0) + 1

    def value(verdicts) -> float:
        return round(sum(r.value_at_cost for r in results if r.verdict in verdicts), 2)

    suppliers: Dict[str, dict] = {}
    for r in results:
        if r.verdict in ("EXPIRED_QUARANTINE", "CRITICAL", "RETURN_WINDOW") and r.qty > 0:
            key = r.supplier or "(no supplier recorded)"
            entry = suppliers.setdefault(key, {"supplier": key, "batches": 0,
                                               "qty": 0.0, "value_at_cost": 0.0})
            entry["batches"] += 1
            entry["qty"] += r.qty
            entry["value_at_cost"] = round(entry["value_at_cost"] + r.value_at_cost, 2)
    return {
        "total_batches": len(results),
        "counts": counts,
        "total_value_at_cost": value({"EXPIRED_QUARANTINE", "NO_EXPIRY_DATE",
                                      "CRITICAL", "RETURN_WINDOW", "WATCH", "OK"}),
        "expired_value": value({"EXPIRED_QUARANTINE"}),
        "return_window_value": value({"CRITICAL", "RETURN_WINDOW"}),
        "projected_leftover_value": round(
            sum(r.leftover_value or 0 for r in results), 2),
        "supplier_return_list": sorted(suppliers.values(),
                                       key=lambda e: -e["value_at_cost"]),
    }


def action_drafts(results: List[BatchResult]) -> List[str]:
    """Ready-to-send EN/BN drafts. Nothing is sent automatically."""
    drafts: List[str] = []
    expired = [r for r in results if r.verdict == "EXPIRED_QUARANTINE" and r.qty > 0]
    if expired:
        lines = ", ".join(f"{r.sku} (batch {r.batch or '?'}, exp {r.expiry})"
                          for r in expired)
        drafts.append(
            "QUARANTINE TODAY (EN): Move off the shelf and do not sell: " + lines)
        drafts.append(
            "আজই আলাদা করুন (BN): মেয়াদ শেষ — তাক থেকে সরিয়ে ফেলুন, বিক্রি করবেন না: "
            + lines)
    by_supplier: Dict[str, List[BatchResult]] = {}
    for r in results:
        if r.verdict in ("CRITICAL", "RETURN_WINDOW") and r.qty > 0:
            by_supplier.setdefault(r.supplier or "(no supplier recorded)", []).append(r)
    for supplier, rows in sorted(by_supplier.items()):
        detail = "; ".join(
            f"{r.sku} batch {r.batch or '?'} exp {r.expiry} qty {_num(r.qty)}"
            for r in rows)
        total = round(sum(r.value_at_cost for r in rows), 2)
        drafts.append(
            f"SUPPLIER RETURN (EN) to {supplier}: The following batches are inside "
            f"the return window (total cost value Tk {total:,.0f}). Please confirm "
            f"return/replacement: {detail}")
        drafts.append(
            f"সরবরাহকারীকে ফেরত (BN) — {supplier}: নিচের ব্যাচগুলো ফেরতের সময়সীমার মধ্যে "
            f"আছে (মোট ক্রয়মূল্য ৳{total:,.0f})। ফেরত/বদলি নিশ্চিত করুন: {detail}")
    return drafts
