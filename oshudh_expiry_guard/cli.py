# SPDX-License-Identifier: MIT
"""Command-line interface for Oshudh Expiry Guard."""
from __future__ import annotations

import argparse
import csv
import io
import json
import sys
from datetime import date

from .core import Policy, action_drafts, audit, parse_date, read_batches, summarize

CSV_FIELDS = ["sku", "generic", "batch", "supplier", "expiry", "days_to_expiry",
              "qty", "unit_cost", "value_at_cost", "verdict", "flags",
              "fefo_rank", "sell_first", "projected_leftover",
              "leftover_value", "needed_monthly_sales"]


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="oshudh-expiry-guard",
        description="Offline batch-expiry and FEFO audit for pharmacies "
                    "and dated stock (Bangladesh-first, EN/BN drafts).")
    p.add_argument("csv_file", help="batch stock CSV (see examples/batches.csv)")
    p.add_argument("--today", help="audit date YYYY-MM-DD (default: today)")
    p.add_argument("--critical-days", type=int, default=30)
    p.add_argument("--return-days", type=int, default=90,
                   help="supplier-return warning window (default 90)")
    p.add_argument("--watch-days", type=int, default=180)
    p.add_argument("--min-shelf-life-days", type=int, default=180,
                   help="flag stock received with less shelf life than this")
    p.add_argument("--format", choices=("text", "json", "csv"), default="text")
    p.add_argument("--drafts", action="store_true",
                   help="append EN/BN quarantine and supplier-return drafts")
    p.add_argument("--strict", action="store_true",
                   help="exit 2 if any batch is expired, critical, or undated")
    return p


def render_text(results, summary, drafts) -> str:
    lines = ["Oshudh Expiry Guard — batch expiry audit", "=" * 44]
    for r in results:
        days = "no date" if r.days_to_expiry is None else f"{r.days_to_expiry}d"
        fefo = " SELL FIRST" if r.sell_first else ""
        flags = f" [{', '.join(r.flags)}]" if r.flags else ""
        lines.append(
            f"{r.verdict:<19} {r.sku} batch {r.batch or '?'} exp {r.expiry or '?'} "
            f"({days}) qty {r.qty:g} value Tk {r.value_at_cost:,.0f}{fefo}{flags}")
        if r.projected_leftover:
            lines.append(
                f"                    projected leftover {r.projected_leftover:.1f} "
                f"(Tk {(r.leftover_value or 0):,.0f} at cost)")
    lines += ["", f"Batches: {summary['total_batches']}  counts: {summary['counts']}",
              f"Expired value: Tk {summary['expired_value']:,.0f} | "
              f"return-window value: Tk {summary['return_window_value']:,.0f} | "
              f"projected leftover value: Tk {summary['projected_leftover_value']:,.0f}"]
    if summary["supplier_return_list"]:
        lines.append("Supplier return list:")
        for e in summary["supplier_return_list"]:
            lines.append(f"  {e['supplier']}: {e['batches']} batch(es), "
                         f"qty {e['qty']:g}, Tk {e['value_at_cost']:,.0f}")
    if drafts:
        lines += ["", "Drafts (review before sending):"] + [f"- {d}" for d in drafts]
    return "\n".join(lines)


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    today = parse_date(args.today) if args.today else date.today()
    if args.today and today is None:
        print(f"error: cannot parse --today {args.today!r}", file=sys.stderr)
        return 2
    policy = Policy(critical_days=args.critical_days, return_days=args.return_days,
                    watch_days=args.watch_days,
                    min_shelf_life_days=args.min_shelf_life_days)
    try:
        batches = read_batches(args.csv_file)
    except OSError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    results = audit(batches, today=today, policy=policy)
    summary = summarize(results)
    drafts = action_drafts(results) if args.drafts else []

    if args.format == "json":
        print(json.dumps({"summary": summary,
                          "batches": [r.to_dict() for r in results],
                          "drafts": drafts}, ensure_ascii=False, indent=2))
    elif args.format == "csv":
        out = io.StringIO()
        writer = csv.DictWriter(out, fieldnames=CSV_FIELDS)
        writer.writeheader()
        for r in results:
            row = r.to_dict()
            row["flags"] = ";".join(row["flags"])
            writer.writerow(row)
        sys.stdout.write(out.getvalue())
    else:
        print(render_text(results, summary, drafts))

    if args.strict and any(r.verdict in ("EXPIRED_QUARANTINE", "CRITICAL",
                                          "NO_EXPIRY_DATE") for r in results):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
