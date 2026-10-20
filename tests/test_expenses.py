from __future__ import annotations

from datetime import date

import pytest

from pocketlog.errors import NotFoundError, ValidationError


def test_last_payer_id_tracks_most_recently_added(repos):
    ids = repos["ids"]
    repo = repos["expenses"]
    assert repo.last_payer_id() is None
    repo.add("First", 1000, "2026-01-01", ids["Alice"], {ids["Bob"]: 1000})
    repo.add("Second", 2000, "2026-01-02", ids["Carol"], {ids["Bob"]: 2000})
    assert repo.last_payer_id() == ids["Carol"]


def test_payer_is_independent_from_sharers(repos):
    ids = repos["ids"]
    expense_id = repos["expenses"].add(
        "Cab",
        30000,
        date(2026, 2, 1),
        ids["Alice"],
        {ids["Bob"]: 15000, ids["Carol"]: 15000},
        notes="Airport",
    )
    expense = repos["expenses"].get(expense_id)
    assert expense.payer_id == ids["Alice"]
    assert {s.participant_id for s in expense.shares} == {ids["Bob"], ids["Carol"]}
    assert expense.amount_paise == 30000
    assert expense.notes == "Airport"


def test_add_update_delete_expense_and_shares(repos):
    ids = repos["ids"]
    repo = repos["expenses"]
    expense_id = repo.add(
        "Lunch", 90000, "2026-03-01", ids["Alice"], {ids["Alice"]: 30000, ids["Bob"]: 30000, ids["Carol"]: 30000}
    )
    repo.update(
        expense_id,
        "Lunch (updated)",
        120000,
        "2026-03-02",
        ids["Bob"],
        {ids["Bob"]: 60000, ids["Carol"]: 60000},
        notes="Updated",
        split_type="custom",
    )
    updated = repo.get(expense_id)
    assert updated.description == "Lunch (updated)"
    assert updated.amount_paise == 120000
    assert updated.payer_id == ids["Bob"]
    assert updated.notes == "Updated"
    assert updated.split_type == "custom"
    assert len(updated.shares) == 2
    assert sum(s.share_paise for s in updated.shares) == 120000

    repo.delete(expense_id)
    with pytest.raises(NotFoundError):
        repo.get(expense_id)
    with pytest.raises(NotFoundError):
        repo.delete(expense_id)
    assert db_share_count(repos) == 0


def db_share_count(repos):
    return repos["db"].conn.execute("SELECT COUNT(*) FROM expense_shares").fetchone()[0]


@pytest.mark.parametrize(
    "kwargs",
    [
        {"description": "  "},
        {"amount_paise": 0},
        {"amount_paise": -1},
        {"shares": {}},
        {"shares": {1: 50, 2: 49}},
        {"shares": {1: 101}},
        {"payer_id": 9999},
    ],
)
def test_expense_validation(repos, kwargs):
    ids = repos["ids"]
    values = {
        "description": "Valid",
        "amount_paise": 100,
        "expense_date": "2026-01-01",
        "payer_id": ids["Alice"],
        "shares": {ids["Alice"]: 100},
    }
    values.update(kwargs)
    with pytest.raises(ValidationError):
        repos["expenses"].add(**values)


def test_unknown_participant_rejected(repos):
    ids = repos["ids"]
    with pytest.raises(ValidationError):
        repos["expenses"].add(
            "Ghost", 100, "2026-01-01", ids["Alice"], {9999: 100}
        )


def test_edit_updates_balances_and_delete_recalculates(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    report = repos["reports"]

    expense_id = expenses.add(
        "Dinner", 10000, "2026-03-05", ids["Alice"], {ids["Alice"]: 5000, ids["Bob"]: 5000}
    )
    balances = {r.participant_id: r.net_paise for r in report.balance_report()[0]}
    assert balances[ids["Alice"]] == 5000
    assert balances[ids["Bob"]] == -5000

    expenses.update(
        expense_id,
        "Dinner",
        6000,
        "2026-03-05",
        ids["Alice"],
        {ids["Alice"]: 3000, ids["Bob"]: 3000},
    )
    balances = {r.participant_id: r.net_paise for r in report.balance_report()[0]}
    assert balances[ids["Alice"]] == 3000
    assert balances[ids["Bob"]] == -3000

    expenses.delete(expense_id)
    assert all(r.net_paise == 0 for r in report.balance_report()[0])


def test_sorting_and_search(repos):
    ids = repos["ids"]
    expenses = repos["expenses"]
    expenses.add("Zoo tickets", 5000, "2026-01-01", ids["Alice"], {ids["Alice"]: 5000})
    expenses.add("Airport cab", 9000, "2026-02-01", ids["Bob"], {ids["Bob"]: 9000})
    expenses.add("Groceries", 12000, "2026-03-01", ids["Carol"], {ids["Carol"]: 12000})

    newest = expenses.list_expenses(sort="date_desc")
    assert [e.description for e in newest] == ["Groceries", "Airport cab", "Zoo tickets"]
    cheapest = expenses.list_expenses(sort="amount_asc")
    assert cheapest[0].description == "Zoo tickets"
    assert [e.description for e in expenses.list_expenses(search="airport")] == ["Airport cab"]
    assert len(expenses.list_expenses(participant_id=ids["Alice"])) == 1
