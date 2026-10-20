from __future__ import annotations

from datetime import date, datetime

from .db import Database
from .errors import NotFoundError, ValidationError
from .models import Expense, ExpenseSummary, Share
from .money import validate_split

SORT_OPTIONS = {
    "date_desc": "e.expense_date DESC, e.id DESC",
    "date_asc": "e.expense_date ASC, e.id ASC",
    "amount_desc": "e.amount_paise DESC, e.id DESC",
    "amount_asc": "e.amount_paise ASC, e.id ASC",
    "description_asc": "lower(e.description) ASC, e.id DESC",
    "payer_asc": "lower(p.name) ASC, e.expense_date DESC, e.id DESC",
}

SORT_LABELS = {
    "date_desc": "Newest first",
    "date_asc": "Oldest first",
    "amount_desc": "Highest amount",
    "amount_asc": "Lowest amount",
    "description_asc": "Description (A–Z)",
    "payer_asc": "Payer (A–Z)",
}


def as_date(value: date | str, field: str = "Date") -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value))
    except (TypeError, ValueError) as exc:
        raise ValidationError(f"{field} must be a valid date.") from exc


def _date_clause(
    column: str,
    start: date | None,
    end: date | None,
    end_exclusive: bool = False,
) -> tuple[str, list[str]]:
    clauses: list[str] = []
    params: list[str] = []
    if start is not None:
        clauses.append(f"{column} >= ?")
        params.append(as_date(start).isoformat())
    if end is not None:
        clauses.append(f"{column} {'<' if end_exclusive else '<='} ?")
        params.append(as_date(end).isoformat())
    return (" AND ".join(clauses), params)


class ExpenseRepository:
    def __init__(self, db: Database):
        self.db = db

    def add(
        self,
        description: str,
        amount_paise: int,
        expense_date: date | str,
        payer_id: int,
        shares: dict[int, int],
        notes: str = "",
        split_type: str = "equal",
    ) -> int:
        values = self._prepare(
            description, amount_paise, expense_date, payer_id, shares, notes, split_type
        )
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO expenses "
                "(description, amount_paise, expense_date, payer_id, notes, split_type) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    values["description"],
                    values["amount_paise"],
                    values["expense_date"],
                    values["payer_id"],
                    values["notes"],
                    values["split_type"],
                ),
            )
            expense_id = int(cursor.lastrowid)
            conn.executemany(
                "INSERT INTO expense_shares (expense_id, participant_id, share_paise) "
                "VALUES (?, ?, ?)",
                [
                    (expense_id, participant_id, share)
                    for participant_id, share in values["shares"].items()
                ],
            )
            return expense_id

    def update(
        self,
        expense_id: int,
        description: str,
        amount_paise: int,
        expense_date: date | str,
        payer_id: int,
        shares: dict[int, int],
        notes: str = "",
        split_type: str = "equal",
    ) -> None:
        self.get(expense_id)
        values = self._prepare(
            description, amount_paise, expense_date, payer_id, shares, notes, split_type
        )
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE expenses SET description = ?, amount_paise = ?, "
                "expense_date = ?, payer_id = ?, notes = ?, split_type = ?, "
                "updated_at = datetime('now') WHERE id = ?",
                (
                    values["description"],
                    values["amount_paise"],
                    values["expense_date"],
                    values["payer_id"],
                    values["notes"],
                    values["split_type"],
                    expense_id,
                ),
            )
            conn.execute(
                "DELETE FROM expense_shares WHERE expense_id = ?", (expense_id,)
            )
            conn.executemany(
                "INSERT INTO expense_shares (expense_id, participant_id, share_paise) "
                "VALUES (?, ?, ?)",
                [
                    (expense_id, participant_id, share)
                    for participant_id, share in values["shares"].items()
                ],
            )

    def delete(self, expense_id: int) -> None:
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
            if cursor.rowcount == 0:
                raise NotFoundError("Expense not found.")

    def get(self, expense_id: int) -> Expense:
        row = self.db.conn.execute(
            "SELECT e.id, e.description, e.amount_paise, e.expense_date, "
            "e.payer_id, e.notes, e.split_type, p.name AS payer_name "
            "FROM expenses e JOIN participants p ON p.id = e.payer_id "
            "WHERE e.id = ?",
            (expense_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError("Expense not found.")
        share_rows = self.db.conn.execute(
            "SELECT s.participant_id, p.name, s.share_paise "
            "FROM expense_shares s JOIN participants p ON p.id = s.participant_id "
            "WHERE s.expense_id = ? ORDER BY s.participant_id",
            (expense_id,),
        ).fetchall()
        return Expense(
            id=row["id"],
            description=row["description"],
            amount_paise=row["amount_paise"],
            expense_date=date.fromisoformat(row["expense_date"]),
            payer_id=row["payer_id"],
            payer_name=row["payer_name"],
            notes=row["notes"],
            split_type=row["split_type"],
            shares=tuple(
                Share(r["participant_id"], r["name"], r["share_paise"])
                for r in share_rows
            ),
        )

    def last_payer_id(self) -> int | None:
        """Payer of the most recently added expense, or None when empty."""
        row = self.db.conn.execute(
            "SELECT payer_id FROM expenses ORDER BY id DESC LIMIT 1"
        ).fetchone()
        return int(row["payer_id"]) if row is not None else None

    def list_expenses(
        self,
        start: date | None = None,
        end: date | None = None,
        participant_id: int | None = None,
        search: str | None = None,
        sort: str = "date_desc",
        limit: int | None = None,
    ) -> list[ExpenseSummary]:
        where, params = _date_clause("e.expense_date", start, end)
        clauses = [where] if where else []
        if participant_id is not None:
            clauses.append(
                "(e.payer_id = ? OR EXISTS ("
                "SELECT 1 FROM expense_shares s "
                "WHERE s.expense_id = e.id AND s.participant_id = ?))"
            )
            params.extend([participant_id, participant_id])
        if search and search.strip():
            term = f"%{search.strip()}%"
            clauses.append(
                "(e.description LIKE ? OR e.notes LIKE ? OR p.name LIKE ?)"
            )
            params.extend([term, term, term])
        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        order_sql = SORT_OPTIONS.get(sort, SORT_OPTIONS["date_desc"])
        limit_sql = ""
        if limit is not None:
            limit_sql = " LIMIT ?"
            params.append(int(limit))
        rows = self.db.conn.execute(
            "SELECT e.id, e.description, e.amount_paise, e.expense_date, "
            "e.payer_id, e.notes, e.split_type, p.name AS payer_name, "
            "(SELECT COUNT(*) FROM expense_shares s WHERE s.expense_id = e.id) "
            "AS shares_count "
            "FROM expenses e JOIN participants p ON p.id = e.payer_id"
            f"{where_sql} ORDER BY {order_sql}{limit_sql}",
            params,
        ).fetchall()
        return [
            ExpenseSummary(
                id=r["id"],
                description=r["description"],
                amount_paise=r["amount_paise"],
                expense_date=date.fromisoformat(r["expense_date"]),
                payer_id=r["payer_id"],
                payer_name=r["payer_name"],
                notes=r["notes"],
                split_type=r["split_type"],
                shares_count=r["shares_count"],
            )
            for r in rows
        ]

    def paid_totals(
        self,
        start: date | None = None,
        end: date | None = None,
        end_exclusive: bool = False,
    ) -> dict[int, int]:
        where, params = _date_clause(
            "e.expense_date", start, end, end_exclusive=end_exclusive
        )
        sql = (
            "SELECT e.payer_id AS participant_id, SUM(e.amount_paise) AS total "
            "FROM expenses e"
        )
        if where:
            sql += " WHERE " + where
        sql += " GROUP BY e.payer_id"
        rows = self.db.conn.execute(sql, params).fetchall()
        return {int(r["participant_id"]): int(r["total"]) for r in rows}

    def share_totals(
        self,
        start: date | None = None,
        end: date | None = None,
        end_exclusive: bool = False,
    ) -> dict[int, int]:
        where, params = _date_clause(
            "e.expense_date", start, end, end_exclusive=end_exclusive
        )
        sql = (
            "SELECT s.participant_id AS participant_id, "
            "SUM(s.share_paise) AS total "
            "FROM expense_shares s JOIN expenses e ON e.id = s.expense_id"
        )
        if where:
            sql += " WHERE " + where
        sql += " GROUP BY s.participant_id"
        rows = self.db.conn.execute(sql, params).fetchall()
        return {int(r["participant_id"]): int(r["total"]) for r in rows}

    def _prepare(
        self,
        description: str,
        amount_paise: int,
        expense_date: date | str,
        payer_id: int,
        shares: dict[int, int],
        notes: str,
        split_type: str,
    ) -> dict:
        clean_description = " ".join(str(description).split())
        if not clean_description:
            raise ValidationError("Description cannot be empty.")
        if len(clean_description) > 200:
            raise ValidationError("Description is too long (max 200 characters).")
        if (
            not isinstance(amount_paise, int)
            or isinstance(amount_paise, bool)
            or amount_paise <= 0
        ):
            raise ValidationError("Amount must be greater than zero.")
        if split_type not in ("equal", "custom"):
            raise ValidationError("Invalid split type.")
        if not isinstance(shares, dict) or not shares:
            raise ValidationError("Select at least one participant to share the expense.")
        normalized_shares: dict[int, int] = {}
        for participant_id, share in shares.items():
            if not isinstance(participant_id, int):
                raise ValidationError("Invalid participant selection.")
            if not isinstance(share, int) or isinstance(share, bool):
                raise ValidationError("Each share must be a whole number of paise.")
            normalized_shares[participant_id] = share
        validate_split(amount_paise, normalized_shares)
        payer = self.db.conn.execute(
            "SELECT 1 FROM participants WHERE id = ?", (payer_id,)
        ).fetchone()
        if payer is None:
            raise ValidationError("Select a valid payer.")
        placeholders = ",".join("?" for _ in normalized_shares)
        found = self.db.conn.execute(
            f"SELECT COUNT(*) FROM participants WHERE id IN ({placeholders})",
            list(normalized_shares.keys()),
        ).fetchone()[0]
        if int(found) != len(normalized_shares):
            raise ValidationError("One or more selected participants no longer exist.")
        return {
            "description": clean_description,
            "amount_paise": amount_paise,
            "expense_date": as_date(expense_date, "Expense date").isoformat(),
            "payer_id": payer_id,
            "notes": str(notes or "").strip()[:2000],
            "split_type": split_type,
            "shares": normalized_shares,
        }
