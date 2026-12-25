# SPDX-License-Identifier: MIT
import io
import json
from datetime import date

from oshudh_expiry_guard import Policy, action_drafts, audit, parse_date, read_batches, summarize
from oshudh_expiry_guard.cli import main

TODAY = date(2026, 12, 26)
CSV = """sku,generic,batch,expiry,qty,unit_cost,supplier,received,monthly_sales
Para 500,Paracetamol,A1,11/2026,30,45,Demo Dist,2026-06-01,20
Para 500,Paracetamol,A2,08/2027,50,45,Demo Dist,2026-11-01,20
Ome 20,Omeprazole,C1,01/2027,120,110,Demo Dist,2026-10-15,25
Syrup,Antacid,F1,,12,90,Sample Supply,2026-09-01,6
"""


def results(csv_text=CSV, **kw):
    return audit(read_batches(io.StringIO(csv_text)), today=TODAY, **kw)


def by_batch(rows):
    return {r.batch: r for r in rows}


def test_month_year_expiry_is_end_of_month():
    assert parse_date("11/2026") == date(2026, 11, 30)
    assert parse_date("02/2028") == date(2028, 2, 29)


def test_date_formats_and_bangla_digits():
    assert parse_date("2027-01-31") == date(2027, 1, 31)
    assert parse_date("31/01/2027") == date(2027, 1, 31)
    assert parse_date("০১/২০২৭") == date(2027, 1, 31)
    assert parse_date("") is None
    assert parse_date("not-a-date") is None


def test_expired_quarantine_verdict():
    assert by_batch(results())["A1"].verdict == "EXPIRED_QUARANTINE"


def test_return_window_verdict():
    r = by_batch(results())["C1"]
    assert r.verdict == "RETURN_WINDOW"
    assert r.days_to_expiry == 36


def test_no_expiry_date_verdict():
    assert by_batch(results())["F1"].verdict == "NO_EXPIRY_DATE"


def test_ok_verdict():
    assert by_batch(results())["A2"].verdict == "OK"


def test_critical_and_watch_windows():
    rows = results("sku,batch,expiry,qty,unit_cost\nX,B1,2027-01-10,5,10\nY,B2,2027-04-01,5,10\n")
    assert by_batch(rows)["B1"].verdict == "CRITICAL"
    assert by_batch(rows)["B2"].verdict == "WATCH"


def test_fefo_sell_first_skips_expired():
    rows = by_batch(results())
    assert rows["A2"].sell_first is True
    assert rows["A1"].sell_first is False
    assert rows["A2"].fefo_rank == 1


def test_fefo_order_earliest_expiry_first():
    rows = results("sku,batch,expiry,qty,unit_cost\nX,LATE,2028-01-01,5,10\nX,EARLY,2027-06-01,5,10\n")
    assert by_batch(rows)["EARLY"].fefo_rank == 1
    assert by_batch(rows)["EARLY"].sell_first is True
    assert by_batch(rows)["LATE"].fefo_rank == 2


def test_sell_through_projection():
    r = by_batch(results())["C1"]
    assert "WILL_NOT_SELL_THROUGH" in r.flags
    assert 89 < r.projected_leftover < 92
    assert r.needed_monthly_sales > 100


def test_expired_leftover_is_full_qty():
    r = by_batch(results())["A1"]
    assert r.projected_leftover == 30
    assert r.leftover_value == 1350


def test_short_dated_receipt_flag():
    assert "SHORT_DATED_RECEIPT" in by_batch(results())["C1"].flags


def test_duplicate_and_conflicting_batch_flags():
    rows = results("sku,batch,expiry,qty,unit_cost\nX,B1,2027-06-01,5,10\nX,B1,2027-09-01,5,10\n")
    for r in rows:
        assert "DUPLICATE_BATCH" in r.flags
        assert "BATCH_EXPIRY_CONFLICT" in r.flags


def test_missing_batch_and_zero_stock_flags():
    rows = results("sku,batch,expiry,qty,unit_cost\nX,,2027-06-01,0,10\n")
    assert "MISSING_BATCH" in rows[0].flags
    assert "ZERO_STOCK" in rows[0].flags


def test_header_aliases_and_bangla_numbers():
    rows = results("brand,lot,exp,strips,tp\nPara,L9,০৬/২০২৭,১০,৫০\n")
    assert rows[0].sku == "Para"
    assert rows[0].qty == 10
    assert rows[0].value_at_cost == 500


def test_summary_values_and_supplier_list():
    s = summarize(results())
    assert s["total_batches"] == 4
    assert s["expired_value"] == 1350
    assert s["return_window_value"] == 13200
    assert s["supplier_return_list"][0]["supplier"] == "Demo Dist"


def test_drafts_en_bn_and_no_auto_send():
    drafts = action_drafts(results())
    assert any(d.startswith("QUARANTINE TODAY (EN)") for d in drafts)
    assert any("আজই আলাদা করুন" in d for d in drafts)
    assert any("SUPPLIER RETURN (EN) to Demo Dist" in d for d in drafts)


def test_custom_policy_windows():
    rows = results(policy=Policy(critical_days=60, return_days=120, watch_days=365))
    assert by_batch(rows)["C1"].verdict == "CRITICAL"


def test_cli_text_json_csv_and_strict(tmp_path, capsys):
    path = tmp_path / "b.csv"
    path.write_text(CSV, encoding="utf-8")
    assert main([str(path), "--today", "2026-12-26"]) == 0
    assert "EXPIRED_QUARANTINE" in capsys.readouterr().out
    assert main([str(path), "--today", "2026-12-26", "--format", "json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["summary"]["expired_value"] == 1350
    assert main([str(path), "--today", "2026-12-26", "--format", "csv"]) == 0
    assert "verdict" in capsys.readouterr().out
    assert main([str(path), "--today", "2026-12-26", "--strict"]) == 2


def test_cli_missing_file_returns_2(capsys):
    assert main(["no-such-file.csv"]) == 2
    assert "error" in capsys.readouterr().err
