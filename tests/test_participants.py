from __future__ import annotations

import pytest

from pocketlog.errors import NotFoundError, ValidationError
from pocketlog.participants import ParticipantRepository


def test_add_list_rename_and_unique_names(db):
    repo = ParticipantRepository(db)
    alice = repo.add("  Alice   Sharma ")
    bob = repo.add("Bob")
    assert repo.get(alice).name == "Alice Sharma"
    assert [p.name for p in repo.list_active()] == ["Alice Sharma", "Bob"]
    with pytest.raises(ValidationError):
        repo.add("alice sharma")
    with pytest.raises(ValidationError):
        repo.add("   ")
    repo.rename(bob, "Robert")
    assert repo.get(bob).name == "Robert"
    with pytest.raises(ValidationError):
        repo.rename(bob, "ALICE SHARMA")
    with pytest.raises(NotFoundError):
        repo.get(999)


def test_deactivate_keeps_history(repos):
    ids = repos["ids"]
    participants = repos["participants"]
    participants.set_active(ids["Bob"], False)
    assert participants.get(ids["Bob"]).active is False
    assert ids["Bob"] not in {p.id for p in participants.list_active()}
    assert ids["Bob"] in {p.id for p in participants.list_all()}

    repos["expenses"].add(
        "Dinner", 10000, "2026-01-10", ids["Alice"], {ids["Bob"]: 10000}
    )
    expenses = repos["expenses"].list_expenses()
    assert expenses[0].description == "Dinner"
    participants.set_active(ids["Bob"], True)
    assert participants.get(ids["Bob"]).active is True
