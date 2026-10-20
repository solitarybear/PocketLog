from __future__ import annotations

from datetime import date

import pytest

from pocketlog.errors import ValidationError
from pocketlog.reports import (
    ALL_TIME,
    CUSTOM,
    PREVIOUS_MONTH,
    SELECTED_MONTH,
    THIS_MONTH,
    THIS_YEAR,
    resolve_period,
)


def test_resolve_period_presets():
    today = date(2026, 3, 15)
    assert resolve_period(THIS_MONTH, today=today).start == date(2026, 3, 1)
    assert resolve_period(THIS_MONTH, today=today).end == date(2026, 3, 31)
    prev = resolve_period(PREVIOUS_MONTH, today=today)
    assert (prev.start, prev.end) == (date(2026, 2, 1), date(2026, 2, 28))
    jan_prev = resolve_period(PREVIOUS_MONTH, today=date(2026, 1, 5))
    assert (jan_prev.start, jan_prev.end) == (date(2025, 12, 1), date(2025, 12, 31))
    selected = resolve_period(SELECTED_MONTH, year=2025, month=11)
    assert (selected.start, selected.end) == (date(2025, 11, 1), date(2025, 11, 30))
    year = resolve_period(THIS_YEAR, today=today)
    assert (year.start, year.end) == (date(2026, 1, 1), date(2026, 12, 31))
    assert resolve_period(ALL_TIME).start is None
    custom = resolve_period(
        CUSTOM, custom_start=date(2026, 1, 2), custom_end=date(2026, 1, 20)
    )
    assert (custom.start, custom.end) == (date(2026, 1, 2), date(2026, 1, 20))
    with pytest.raises(ValidationError):
        resolve_period(CUSTOM, custom_start=date(2026, 2, 1), custom_end=date(2026, 1, 1))
    with pytest.raises(ValidationError):
        resolve_period("nonsense")


def test_period_report_distinguishes_opening_and_period_activity(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    settlements = repos["settlements"]

    # January: Alice pays 1000 for Alice/Bob equally -> Alice +500, Bob -500.
    expenses.add("Jan dinner", 100000, "2026-01-10", ids["Alice"], {ids["Alice"]: 50000, ids["Bob"]: 50000})
    # February: Bob pays 600 for all three -> Bob +400, Alice -200, Carol -200.
    expenses.add("Feb lunch", 60000, "2026-02-10", ids["Bob"], {ids["Alice"]: 20000, ids["Bob"]: 20000, ids["Carol"]: 20000})
    # March: Carol pays 300 for Carol only. A settlement also falls in March.
    expenses.add("Mar book", 30000, "2026-03-10", ids["Carol"], {ids["Carol"]: 30000})
    settlements.add(ids["Bob"], ids["Alice"], 10000, "2026-03-12")

    report = repos["reports"].period_report(
        resolve_period(SELECTED_MONTH, year=2026, month=3)
    )
    assert report.total_paise == 30000
    assert report.expense_count == 1
    by_id = {r.participant_id: r for r in report.rows}
    # March activity only.
    assert by_id[ids["Carol"]].paid_paise == 30000
    assert by_id[ids["Carol"]].share_paise == 30000
    assert by_id[ids["Carol"]].net_period_paise == 0
    assert by_id[ids["Alice"]].net_period_paise == 0
    # Opening at 1 March includes January + February.
    assert by_id[ids["Alice"]].opening_paise == 30000
    assert by_id[ids["Bob"]].opening_paise == -10000
    assert by_id[ids["Carol"]].opening_paise == -20000
    # Closing includes the March settlement.
    assert by_id[ids["Alice"]].closing_paise == 20000
    assert by_id[ids["Bob"]].closing_paise == 0
    assert by_id[ids["Carol"]].closing_paise == -20000
    assert sum(r.closing_paise for r in report.rows) == 0


def test_period_filter_and_participant_filter(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    expenses.add("A", 1000, "2025-12-31", ids["Alice"], {ids["Alice"]: 1000})
    expenses.add("B", 2000, "2026-01-01", ids["Bob"], {ids["Bob"]: 2000})
    expenses.add("C", 3000, "2026-02-15", ids["Carol"], {ids["Carol"]: 3000})
    expenses.add("D", 4000, "2026-03-01", ids["Alice"], {ids["Bob"]: 4000})

    jan = repos["reports"].period_report(
        resolve_period(SELECTED_MONTH, year=2026, month=1)
    )
    assert jan.total_paise == 2000
    assert jan.expense_count == 1

    custom = repos["reports"].period_report(
        resolve_period(
            CUSTOM, custom_start=date(2026, 1, 1), custom_end=date(2026, 2, 28)
        )
    )
    assert custom.total_paise == 5000

    alice_only = repos["reports"].period_report(
        resolve_period(ALL_TIME), participant_id=ids["Alice"]
    )
    assert alice_only.expense_count == 2
    assert alice_only.total_paise == 5000
    assert [r.participant_id for r in alice_only.rows] == [ids["Alice"]]


def test_search_and_sorting_in_report(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    expenses.add("Zebra", 1000, "2026-01-01", ids["Alice"], {ids["Alice"]: 1000})
    expenses.add("Apple", 3000, "2026-01-02", ids["Alice"], {ids["Alice"]: 3000})
    report = repos["reports"].period_report(
        resolve_period(ALL_TIME), search="app", sort="amount_desc"
    )
    assert [e.description for e in report.expenses] == ["Apple"]


def test_editing_and_deleting_expenses_recalculates_reports(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    start = resolve_period(SELECTED_MONTH, year=2026, month=1)
    expense_id = expenses.add(
        "Lunch", 10000, "2026-01-05", ids["Alice"], {ids["Alice"]: 5000, ids["Bob"]: 5000}
    )
    report = repos["reports"].period_report(start)
    assert {r.participant_id: r.closing_paise for r in report.rows}[ids["Bob"]] == -5000

    expenses.update(
        expense_id,
        "Lunch",
        20000,
        "2026-01-06",
        ids["Alice"],
        {ids["Alice"]: 10000, ids["Bob"]: 10000},
    )
    report = repos["reports"].period_report(start)
    assert {r.participant_id: r.closing_paise for r in report.rows}[ids["Bob"]] == -10000

    expenses.delete(expense_id)
    report = repos["reports"].period_report(start)
    assert all(r.closing_paise == 0 for r in report.rows)


def test_settlement_changes_balances_not_expenses(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    settlements = repos["settlements"]
    expense_id = expenses.add(
        "Dinner", 10000, "2026-01-01", ids["Alice"], {ids["Alice"]: 5000, ids["Bob"]: 5000}
    )
    before = expenses.get(expense_id)
    settlements.add(ids["Bob"], ids["Alice"], 5000, "2026-01-02")
    after = expenses.get(expense_id)
    assert before == after
    rows, transfers = repos["reports"].balance_report()
    by_id = {r.participant_id: r.net_paise for r in rows}
    assert by_id[ids["Alice"]] == 0
    assert by_id[ids["Bob"]] == 0
    assert transfers == []


def test_settlement_validation(repos):
    ids = repos["ids"]
    with pytest.raises(ValidationError):
        repos["settlements"].add(ids["Alice"], ids["Alice"], 100, "2026-01-01")
    with pytest.raises(ValidationError):
        repos["settlements"].add(ids["Alice"], ids["Bob"], 0, "2026-01-01")
    with pytest.raises(ValidationError):
        repos["settlements"].add(999, ids["Bob"], 100, "2026-01-01")
    with pytest.raises(ValidationError):
        repos["settlements"].add(ids["Alice"], ids["Bob"], 100, "not-a-date")


def test_balance_report_as_of_date(repos):
    ids = repos["ids"]
    repos["expenses"].add(
        "Early", 1000, "2026-01-01", ids["Alice"], {ids["Alice"]: 500, ids["Bob"]: 500}
    )
    repos["expenses"].add(
        "Late", 1000, "2026-02-01", ids["Alice"], {ids["Alice"]: 500, ids["Bob"]: 500}
    )
    rows, _ = repos["reports"].balance_report(as_of=date(2026, 1, 31))
    by_id = {r.participant_id: r.net_paise for r in rows}
    assert by_id[ids["Alice"]] == 500
    assert by_id[ids["Bob"]] == -500
    rows, _ = repos["reports"].balance_report()
    assert {r.participant_id: r.net_paise for r in rows}[ids["Alice"]] == 1000
