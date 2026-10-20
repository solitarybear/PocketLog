from __future__ import annotations

import sqlite3

from .db import Database
from .errors import NotFoundError, ValidationError
from .models import Participant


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
                    "INSERT INTO participants (name) VALUES (?)", (clean,)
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
