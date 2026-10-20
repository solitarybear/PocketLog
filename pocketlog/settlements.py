from __future__ import annotations

from datetime import date

from .db import Database
from .errors import NotFoundError, ValidationError
from .expenses import _date_clause, as_date
from .models import Settlement


class SettlementRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(
        self,
        from_participant_id: int,
        to_participant_id: int,
        amount_paise: int,
        settlement_date: date | str,
        notes: str = "",
    ) -> int:
        if from_participant_id == to_participant_id:
            raise ValidationError("A settlement needs two different participants.")
        if (
            not isinstance(amount_paise, int)
            or isinstance(amount_paise, bool)
            or amount_paise <= 0
        ):
            raise ValidationError("Settlement amount must be greater than zero.")
        for participant_id in (from_participant_id, to_participant_id):
            if self.db.conn.execute(
                "SELECT 1 FROM participants WHERE id = ?", (participant_id,)
            ).fetchone() is None:
                raise ValidationError("Select valid participants.")
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO settlements "
                "(from_participant_id, to_participant_id, amount_paise, "
                "settlement_date, notes) VALUES (?, ?, ?, ?, ?)",
                (
                    from_participant_id,
                    to_participant_id,
                    amount_paise,
                    as_date(settlement_date, "Settlement date").isoformat(),
                    str(notes or "").strip()[:2000],
                ),
            )
            return int(cursor.lastrowid)

    def delete(self, settlement_id: int) -> None:
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "DELETE FROM settlements WHERE id = ?", (settlement_id,)
            )
            if cursor.rowcount == 0:
                raise NotFoundError("Settlement not found.")

    def get(self, settlement_id: int) -> Settlement:
        rows = self._query(where="s.id = ?", params=[settlement_id])
        if not rows:
            raise NotFoundError("Settlement not found.")
        return rows[0]

    def list(
        self,
        start: date | None = None,
        end: date | None = None,
        participant_id: int | None = None,
    ) -> list[Settlement]:
        where, params = _date_clause("s.settlement_date", start, end)
        if participant_id is not None:
            condition = "(s.from_participant_id = ? OR s.to_participant_id = ?)"
            where = f"{where} AND {condition}" if where else condition
            params.extend([participant_id, participant_id])
        return self._query(where=where or None, params=params)

    def sent_totals(
        self,
        start: date | None = None,
        end: date | None = None,
        end_exclusive: bool = False,
    ) -> dict[int, int]:
        return self._totals(
            "from_participant_id", start, end, end_exclusive=end_exclusive
        )

    def received_totals(
        self,
        start: date | None = None,
        end: date | None = None,
        end_exclusive: bool = False,
    ) -> dict[int, int]:
        return self._totals(
            "to_participant_id", start, end, end_exclusive=end_exclusive
        )

    def _totals(
        self,
        column: str,
        start: date | None,
        end: date | None,
        end_exclusive: bool,
    ) -> dict[int, int]:
        where, params = _date_clause(
            "settlement_date", start, end, end_exclusive=end_exclusive
        )
        sql = (
            f"SELECT {column} AS participant_id, SUM(amount_paise) AS total "
            "FROM settlements"
        )
        if where:
            sql += " WHERE " + where
        sql += f" GROUP BY {column}"
        rows = self.db.conn.execute(sql, params).fetchall()
        return {int(r["participant_id"]): int(r["total"]) for r in rows}

    def _query(self, where: str | None, params: list) -> list[Settlement]:
        sql = (
            "SELECT s.id, s.from_participant_id, pf.name AS from_name, "
            "s.to_participant_id, pt.name AS to_name, s.amount_paise, "
            "s.settlement_date, s.notes "
            "FROM settlements s "
            "JOIN participants pf ON pf.id = s.from_participant_id "
            "JOIN participants pt ON pt.id = s.to_participant_id"
        )
        if where:
            sql += " WHERE " + where
        sql += " ORDER BY s.settlement_date DESC, s.id DESC"
        rows = self.db.conn.execute(sql, params).fetchall()
        return [
            Settlement(
                id=r["id"],
                from_participant_id=r["from_participant_id"],
                from_name=r["from_name"],
                to_participant_id=r["to_participant_id"],
                to_name=r["to_name"],
                amount_paise=r["amount_paise"],
                settlement_date=date.fromisoformat(r["settlement_date"]),
                notes=r["notes"],
            )
            for r in rows
        ]
