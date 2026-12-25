<p align="center"><img src="assets/banner.svg" alt="Oshudh Expiry Guard" width="100%"></p>

<h1 align="center">Oshudh Expiry Guard</h1>

<p align="center"><strong>Sell the batch that expires first. Return the rest while the supplier still takes it.</strong></p>

<p align="center">
  <img alt="License: MIT" src="https://img.shields.io/badge/License-MIT-yellow.svg">
  <img alt="CI" src="https://github.com/abusamet/oshudh-expiry-guard/actions/workflows/ci.yml/badge.svg">
  <img alt="Version" src="https://img.shields.io/badge/version-0.1.0-blue.svg">
  <img alt="Python" src="https://img.shields.io/badge/Python-3.9%2B-3776AB.svg">
  <img alt="PRs Welcome" src="https://img.shields.io/badge/PRs-Welcome-brightgreen.svg">
</p>

An offline batch-expiry and FEFO (first-expiry, first-out) audit for Bangladeshi pharmacies and any dated stock. Point it at the batch list you already keep in a spreadsheet: it flags expired stock to quarantine today, batches inside the 90-day supplier-return window, undated stock, duplicate batches, short-dated deliveries, and — using your monthly sales rate — the taka that will still be on the shelf when expiry hits.

## Why This Exists

A general POS knows you have 40 strips. A pharmacy needs to know they are 12 from a batch expiring in November, 18 from one expiring in March, and 10 that arrived yesterday. Distributors do not ship in expiry order, so first-in-first-out quietly leaves short-dated medicine at the back of the shelf until it is worthless — and past expiry it cannot be sold at all. Full pharmacy POS systems solve this, but a shop still running on a notebook or spreadsheet needs the audit before it can justify the system. This tool is that audit: one CSV in, a prioritised action list out, no account, no network, no patient data.

## Key Features

- **Verdicts per batch** — `EXPIRED_QUARANTINE`, `CRITICAL` (≤30 days), `RETURN_WINDOW` (≤90 days), `WATCH` (≤180 days), `OK`, `NO_EXPIRY_DATE`; every window is configurable.
- **FEFO sell-first ranking** — per medicine, the earliest-expiring live batch is marked `SELL FIRST`; expired batches are never ranked.
- **Sell-through projection** — with a `monthly_sales` column, projects leftover quantity and taka at cost on the expiry date, plus the monthly sales rate needed to clear the batch.
- **Receiving checks** — flags `SHORT_DATED_RECEIPT` (delivered with under 180 days of shelf life by default), `DUPLICATE_BATCH`, `BATCH_EXPIRY_CONFLICT`, `MISSING_BATCH`, `ZERO_STOCK`.
- **Supplier return list** — expired/critical/return-window batches grouped by supplier with quantities and cost value, ready to hand to the distributor's representative.
- **EN/BN action drafts** — quarantine and supplier-return messages in English and Bangla, for your review; nothing is ever sent automatically.
- **Bangladesh-friendly parsing** — `MM/YYYY` strip expiry (end of month), Bangla digits, flexible CSV headers (`brand/lot/exp/strips/tp` all work).
- **Text, JSON, and CSV output**, plus `--strict` exit code 2 for cron/CI alerting. Pure Python standard library.

## Architecture

<p align="center"><img src="assets/architecture.svg" alt="Architecture: batch CSV to expiry audit to sell-through to action drafts" width="100%"></p>

Your batch CSV → verdicts and FEFO ranking → sell-through projection in taka → quarantine/return drafts. Everything runs locally; the CSV never leaves your machine.

## Quick Start

```bash
git clone https://github.com/abusamet/oshudh-expiry-guard.git
cd oshudh-expiry-guard
python -m oshudh_expiry_guard examples/batches.csv --today 2026-12-26 --drafts
```

Verified output (fictional sample data):

```text
Oshudh Expiry Guard — batch expiry audit
============================================
EXPIRED_QUARANTINE  Example Cetirizine 10mg batch D19 exp 2026-10-31 (-56d) qty 18 value Tk 630
EXPIRED_QUARANTINE  Example Paracetamol 500mg batch A24 exp 2026-11-30 (-26d) qty 30 value Tk 1,350
NO_EXPIRY_DATE      Example Antacid Syrup 200ml batch F31 exp ? (no date) qty 12 value Tk 1,080
RETURN_WINDOW       Example Omeprazole 20mg batch C07 exp 2027-01-31 (36d) qty 120 value Tk 13,200 SELL FIRST [SHORT_DATED_RECEIPT, WILL_NOT_SELL_THROUGH]
...
Expired value: Tk 1,980 | return-window value: Tk 13,200 | projected leftover value: Tk 15,235
```

Your own CSV needs at least `sku,batch,expiry,qty,unit_cost`; add `supplier,received,monthly_sales` to unlock the return list, short-dated checks, and projections:

```bash
python -m oshudh_expiry_guard my-batches.csv --drafts
python -m oshudh_expiry_guard my-batches.csv --format json > audit.json
python -m oshudh_expiry_guard my-batches.csv --return-days 60 --strict   # cron/CI alerting
python -m pytest -q
```

## Agentic Prompts & Automation

- [`prompts/system_agent.md`](prompts/system_agent.md) — a guardrailed system prompt for an AI expiry assistant: quarantine expired stock, never invent supplier terms, quote only audited taka figures, no clinical advice.
- [`prompts/automation_workflow.md`](prompts/automation_workflow.md) — the weekly sweep: export CSV, audit with `--strict`, review drafts, shrink orders for repeat `WILL_NOT_SELL_THROUGH` medicines.

## Honest Limitations

- This is an audit, not a POS: it does not sell, decrement stock, or block a till. It tells you what to move, return, and stop reordering.
- Projections assume your `monthly_sales` rate stays flat; seasonality is not modelled.
- Supplier return terms vary by distributor — the 90-day window is a warning line, not a promise that any supplier accepts returns.
- Expiry dates are only as good as the CSV. Undated batches are flagged, never guessed.

## Roadmap

- Strip/tablet unit conversion for loose-tablet selling.
- Month-over-month leftover trend from saved JSON audits.
- Optional MCP server wrapper so AI agents can run the audit directly.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). Sample data must stay obviously fictional — never commit real pharmacy, patient, or pricing data.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 Abu Samet Ibna Haque.
