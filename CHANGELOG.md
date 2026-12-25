# Changelog

## v0.1.0 — 2026-12-26

- Initial release: offline CSV batch-expiry audit with EXPIRED_QUARANTINE /
  CRITICAL / RETURN_WINDOW / WATCH / OK / NO_EXPIRY_DATE verdicts.
- FEFO sell-first ranking per SKU, duplicate/conflicting batch and
  short-dated receipt flags, sell-through leftover projection in taka.
- Supplier return list, EN/BN quarantine and return drafts, text/JSON/CSV
  output, strict exit code, Bangla-digit and MM/YYYY expiry parsing.
