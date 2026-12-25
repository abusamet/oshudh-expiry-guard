# Automation workflow — weekly expiry sweep

1. Export the batch stock list to CSV (sku, batch, expiry, qty, unit_cost,
   supplier, received, monthly_sales).
2. Run:
   `python -m oshudh_expiry_guard batches.csv --drafts --format json > audit.json`
3. In CI or cron, add `--strict` so expired/critical/undated batches fail
   the job and alert the owner the same day.
4. Owner reviews the quarantine and supplier-return drafts, moves expired
   stock off the shelf, and sends return lists to distributors.
5. Monthly: compare `projected_leftover_value` month over month; shrink
   order quantities for SKUs that keep appearing as WILL_NOT_SELL_THROUGH.
6. Receiving rule: reject or escalate any delivery flagged
   SHORT_DATED_RECEIPT before it reaches the shelf.
