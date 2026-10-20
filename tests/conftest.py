from __future__ import annotations

import pytest

from pocketlog.db import Database
from pocketlog.expenses import ExpenseRepository
from pocketlog.participants import ParticipantRepository
from pocketlog.reports import ReportService
from pocketlog.settlements import SettlementRepository


@pytest.fixture
def db(tmp_path):
    database = Database(tmp_path / "test.db")
    yield database
    database.close()


@pytest.fixture
def participants(db):
    repo = ParticipantRepository(db)
    ids = {}
    for name in ("Alice", "Bob", "Carol", "Dinesh"):
        ids[name] = repo.add(name)
    return ids


@pytest.fixture
def repos(db, participants):
    return {
        "db": db,
        "participants": ParticipantRepository(db),
        "expenses": ExpenseRepository(db),
        "settlements": SettlementRepository(db),
        "reports": ReportService(db),
        "ids": participants,
    }
