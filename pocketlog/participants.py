from __future__ import annotations

import sqlite3
from datetime import date

from .db import Database
from .errors import NotFoundError, ValidationError
from .models import Participant

ORDER_CUSTOM = "custom"
ORDER_ALPHABETICAL = "alphabetical"
ORDER_FREQUENT = "frequent"
ORDER_MODES = (ORDER_CUSTOM, ORDER_ALPHABETICAL, ORDER_FREQUENT)
ORDER_LABELS = {
    ORDER_ALPHABETICAL: "Alphabetical (A–Z)",
    ORDER_FREQUENT: "Most used this month",
    ORDER_CUSTOM: "Custom (drag to reorder)",
}


def _month_start(day: date) -> date:
    return day.replace(day=1)


def _previous_month_start(day: date) -> date:
    first = _month_start(day)
    return (first.replace(year=first.year - 1, month=12) if first.month == 1
            else first.replace(month=first.month - 1))


class ParticipantRepository:
    def __init__(self, db: Database):
        self.db = db

    def list_all(self) -> list[Participant]:
        rows = self.db.conn.execute(
            "SELECT id, name, active FROM participants "
            "ORDER BY active DESC, lower(name), id"
        ).fetchall()
        return [Participant(r["id"], r["name"], bool(r["active"])) for r in rows]

    def list_active(self) -> list[Participant]:
        return [p for p in self.list_all() if p.active]

    def list_ordered(self, mode: str = ORDER_ALPHABETICAL, today: date | None = None) -> list[Participant]:
        """Return active participants first, ordered by the chosen mode.

        ``frequent`` ranks by how many expenses each person took part in
        (as payer or sharer) during the current calendar month, then the
        previous month, then alphabetically, so newly busy friends rise quickly.
        """
        people = self.list_all()
        if mode == ORDER_CUSTOM:
            order = {
                int(r["id"]): int(r["sort_order"])
                for r in self.db.conn.execute("SELECT id, sort_order FROM participants")
            }
            key = lambda p: (not p.active, order.get(p.id, 0), p.name.lower(), p.id)
        elif mode == ORDER_FREQUENT:
            today = today or date.today()
            current = self.usage_counts(_month_start(today), today)
            previous = self.usage_counts(_previous_month_start(today), _month_start(today), end_exclusive=True)
            key = lambda p: (not p.active, -current.get(p.id, 0), -previous.get(p.id, 0),
                             p.name.lower(), p.id)
        else:
            key = lambda p: (not p.active, p.name.lower(), p.id)
        return sorted(people, key=key)

    def usage_counts(self, start: date, end: date, end_exclusive: bool = False) -> dict[int, int]:
        """Number of expenses each participant paid for or shared in a date range."""
        op = "<" if end_exclusive else "<="
        rows = self.db.conn.execute(
            "SELECT pid, COUNT(DISTINCT eid) AS n FROM ("
            "  SELECT e.payer_id AS pid, e.id AS eid FROM expenses e "
            f"  WHERE e.expense_date >= ? AND e.expense_date {op} ? "
            "  UNION ALL "
            "  SELECT s.participant_id, e.id FROM expense_shares s JOIN expenses e ON e.id = s.expense_id "
            f"  WHERE e.expense_date >= ? AND e.expense_date {op} ?"
            ") GROUP BY pid",
            (start.isoformat(), end.isoformat(), start.isoformat(), end.isoformat()),
        ).fetchall()
        return {int(r["pid"]): int(r["n"]) for r in rows}

    def set_custom_order(self, participant_ids: list[int]) -> None:
        """Save a custom order; ids not listed keep their place after the listed ones."""
        known = [p.id for p in self.list_ordered(ORDER_CUSTOM)]
        wanted = [pid for pid in dict.fromkeys(participant_ids) if pid in known]
        final = wanted + [pid for pid in known if pid not in wanted]
        with self.db.transaction() as conn:
            conn.executemany(
                "UPDATE participants SET sort_order = ? WHERE id = ?",
                [(index, pid) for index, pid in enumerate(final)],
            )

    # ----- owner ----------------------------------------------------------
    def owner_id(self) -> int | None:
        """The person who keeps this PocketLog ("you"), or None when not set."""
        value = self.db.get_setting("owner_id")
        if value is None:
            return None
        try:
            owner = int(value)
        except ValueError:
            return None
        exists = self.db.conn.execute("SELECT 1 FROM participants WHERE id = ?", (owner,)).fetchone()
        return owner if exists else None

    def set_owner_id(self, participant_id: int | None) -> None:
        if participant_id is not None:
            self.get(participant_id)
        self.db.set_setting("owner_id", None if participant_id is None else str(int(participant_id)))

    def get(self, participant_id: int) -> Participant:
        row = self.db.conn.execute(
            "SELECT id, name, active FROM participants WHERE id = ?",
            (participant_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError("Participant not found.")
        return Participant(row["id"], row["name"], bool(row["active"]))

    def add(self, name: str) -> int:
        clean = self._clean_name(name)
        if self._name_exists(clean):
            raise ValidationError(f'A participant named "{clean}" already exists.')
        try:
            with self.db.transaction() as conn:
                cursor = conn.execute(
                    "INSERT INTO participants (name, sort_order) VALUES "
                    "(?, (SELECT COALESCE(MAX(sort_order), -1) + 1 FROM participants))",
                    (clean,),
                )
                return int(cursor.lastrowid)
        except sqlite3.IntegrityError as exc:
            raise ValidationError("That participant name is already in use.") from exc

    def rename(self, participant_id: int, name: str) -> None:
        clean = self._clean_name(name)
        self.get(participant_id)
        if self._name_exists(clean, exclude_id=participant_id):
            raise ValidationError(f'A participant named "{clean}" already exists.')
        try:
            with self.db.transaction() as conn:
                conn.execute(
                    "UPDATE participants SET name = ? WHERE id = ?",
                    (clean, participant_id),
                )
        except sqlite3.IntegrityError as exc:
            raise ValidationError("That participant name is already in use.") from exc

    def set_active(self, participant_id: int, active: bool) -> None:
        self.get(participant_id)
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE participants SET active = ? WHERE id = ?",
                (1 if active else 0, participant_id),
            )

    def _name_exists(self, name: str, exclude_id: int | None = None) -> bool:
        if exclude_id is None:
            row = self.db.conn.execute(
                "SELECT 1 FROM participants WHERE lower(name) = lower(?)",
                (name,),
            ).fetchone()
        else:
            row = self.db.conn.execute(
                "SELECT 1 FROM participants "
                "WHERE lower(name) = lower(?) AND id <> ?",
                (name, exclude_id),
            ).fetchone()
        return row is not None

    @staticmethod
    def _clean_name(name: str) -> str:
        clean = " ".join(str(name).split())
        if not clean:
            raise ValidationError("Participant name cannot be empty.")
        if len(clean) > 80:
            raise ValidationError("Participant name is too long (max 80 characters).")
        return clean
