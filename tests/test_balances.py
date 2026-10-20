from __future__ import annotations

import pytest

from pocketlog.balances import build_balance_rows, minimal_transfers
from pocketlog.errors import ValidationError
from pocketlog.models import Participant


def make_rows(paid, shares, sent=None, received=None, ids=None):
    sent = sent or {}
    received = received or {}
    ids = ids or {1: "Alice", 2: "Bob", 3: "Carol", 4: "Dinesh"}
    participants = [Participant(pid, name, True) for pid, name in ids.items()]
    return build_balance_rows(participants, paid, shares, sent, received)


def test_net_balance_formula_and_settlements():
    rows = make_rows(
        paid={1: 10000, 2: 0},
        shares={1: 4000, 2: 6000},
        sent={2: 1000},
        received={1: 1000},
    )
    by_id = {r.participant_id: r for r in rows}
    assert by_id[1].net_paise == 10000 - 4000 - 1000
    assert by_id[2].net_paise == 0 - 6000 + 1000
    assert sum(r.net_paise for r in rows) == 0


def test_minimal_transfers_are_deterministic_and_valid():
    rows = make_rows(
        paid={1: 10000},
        shares={1: 2500, 2: 2500, 3: 2500, 4: 2500},
    )
    transfers = minimal_transfers(rows)
    assert transfers == minimal_transfers(rows)
    assert sum(t.amount_paise for t in transfers) == 7500
    assert all(t.from_participant_id != t.to_participant_id for t in transfers)
    assert all(t.to_participant_id == 1 for t in transfers)
    assert {t.from_participant_id for t in transfers} == {2, 3, 4}
    assert len(transfers) <= len(rows) - 1


def test_minimal_transfers_complex_netting():
    rows = make_rows(
        paid={1: 12000, 2: 3000, 3: 0},
        shares={1: 5000, 2: 5000, 3: 5000},
    )
    # Nets: Alice +7000, Bob -2000, Carol -5000.
    transfers = minimal_transfers(rows)
    assert len(transfers) == 2
    assert {(t.from_participant_id, t.to_participant_id, t.amount_paise) for t in transfers} == {
        (3, 1, 5000),
        (2, 1, 2000),
    }


def test_minimal_transfers_requires_zero_sum():
    rows = make_rows(paid={1: 100}, shares={1: 0})
    with pytest.raises(ValidationError):
        minimal_transfers(rows)
