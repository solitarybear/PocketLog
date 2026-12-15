from __future__ import annotations

from datetime import date, datetime

from .db import Database
from .errors import NotFoundError, ValidationError
from .models import Expense, ExpenseSummary, Share
from .money import validate_split
from .participants import ParticipantRepository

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
        credit_card_id: int | None = None,
        hisaab_done: bool = False,
        charges: dict[int, int] | None = None,
        charges_split: str = "equal",
    ) -> int:
        """``shares`` are full shares (summing to the amount); ``charges`` is the
        part of each share that is extra charges, if any."""
        values = self._prepare(
            description, amount_paise, expense_date, payer_id, shares, notes, split_type, credit_card_id,
            charges=charges, charges_split=charges_split,
        )
        with self.db.transaction() as conn:
            cursor = conn.execute(
                "INSERT INTO expenses "
                "(description, amount_paise, expense_date, payer_id, notes, split_type, "
                "credit_card_id, hisaab_done, charges_paise, charges_split) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    values["description"],
                    values["amount_paise"],
                    values["expense_date"],
                    values["payer_id"],
                    values["notes"],
                    values["split_type"],
                    values["credit_card_id"],
                    1 if hisaab_done else 0,
                    values["charges_paise"],
                    values["charges_split"],
                ),
            )
            expense_id = int(cursor.lastrowid)
            conn.executemany(
                "INSERT INTO expense_shares (expense_id, participant_id, share_paise, charge_paise) "
                "VALUES (?, ?, ?, ?)",
                [
                    (expense_id, participant_id, share, values["charges"].get(participant_id, 0))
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
        credit_card_id: int | None = None,
        hisaab_done: bool | None = None,
        charges: dict[int, int] | None = None,
        charges_split: str = "equal",
    ) -> None:
        existing = self.get(expense_id)
        if hisaab_done is None:
            hisaab_done = existing.hisaab_done
        values = self._prepare(
            description, amount_paise, expense_date, payer_id, shares, notes, split_type, credit_card_id,
            allowed_archived_card=existing.credit_card_id,
            charges=charges, charges_split=charges_split,
        )
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE expenses SET description = ?, amount_paise = ?, "
                "expense_date = ?, payer_id = ?, notes = ?, split_type = ?, credit_card_id = ?, "
                "hisaab_done = ?, charges_paise = ?, charges_split = ?, updated_at = datetime('now') WHERE id = ?",
                (
                    values["description"],
                    values["amount_paise"],
                    values["expense_date"],
                    values["payer_id"],
                    values["notes"],
                    values["split_type"],
                    values["credit_card_id"],
                    1 if hisaab_done else 0,
                    values["charges_paise"],
                    values["charges_split"],
                    expense_id,
                ),
            )
            conn.execute(
                "DELETE FROM expense_shares WHERE expense_id = ?", (expense_id,)
            )
            conn.executemany(
                "INSERT INTO expense_shares (expense_id, participant_id, share_paise, charge_paise) "
                "VALUES (?, ?, ?, ?)",
                [
                    (expense_id, participant_id, share, values["charges"].get(participant_id, 0))
                    for participant_id, share in values["shares"].items()
                ],
            )

    def delete(self, expense_id: int) -> None:
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM expenses WHERE id = ?", (expense_id,))
            if cursor.rowcount == 0:
                raise NotFoundError("Expense not found.")

    def set_hisaab_done(self, expense_ids, done: bool = True) -> int:
        """Mark one or many expenses as shared with everyone (or not). Returns rows changed."""
        if isinstance(expense_ids, int):
            expense_ids = [expense_ids]
        ids = [int(i) for i in expense_ids]
        if not ids:
            return 0
        with self.db.transaction() as conn:
            changed = 0
            for start in range(0, len(ids), 500):
                chunk = ids[start:start + 500]
                marks = ",".join("?" for _ in chunk)
                changed += conn.execute(
                    f"UPDATE expenses SET hisaab_done = ? WHERE id IN ({marks})",
                    [1 if done else 0, *chunk],
                ).rowcount
        return changed

    def _owner_only_sql(self) -> tuple[str, list]:
        """SQL flag: the owner paid and is the only sharer (nothing to tell anyone)."""
        owner = ParticipantRepository(self.db).owner_id()
        if owner is None:
            return "0", []
        return (
            "(e.payer_id = ? AND NOT EXISTS (SELECT 1 FROM expense_shares os "
            "WHERE os.expense_id = e.id AND os.participant_id <> ?))",
            [owner, owner],
        )

    def pending_hisaab_count(self) -> int:
        owner_sql, owner_params = self._owner_only_sql()
        row = self.db.conn.execute(
            f"SELECT COUNT(*) FROM expenses e WHERE e.hisaab_done = 0 AND NOT {owner_sql}",
            owner_params,
        ).fetchone()
        return int(row[0])

    def get(self, expense_id: int) -> Expense:
        row = self.db.conn.execute(
            "SELECT e.id, e.description, e.amount_paise, e.expense_date, "
            "e.payer_id, e.notes, e.split_type, e.credit_card_id, e.hisaab_done, "
            "e.charges_paise, e.charges_split, "
            "p.name AS payer_name, COALESCE(c.name, 'Savings account') AS payment_name "
            "FROM expenses e JOIN participants p ON p.id = e.payer_id "
            "LEFT JOIN credit_cards c ON c.id = e.credit_card_id "
            "WHERE e.id = ?",
            (expense_id,),
        ).fetchone()
        if row is None:
            raise NotFoundError("Expense not found.")
        share_rows = self.db.conn.execute(
            "SELECT s.participant_id, p.name, s.share_paise, s.charge_paise "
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
            credit_card_id=row["credit_card_id"],
            payment_name=row["payment_name"],
            hisaab_done=bool(row["hisaab_done"]),
            charges_paise=row["charges_paise"],
            charges_split=row["charges_split"],
            shares=tuple(
                Share(r["participant_id"], r["name"], r["share_paise"], r["charge_paise"])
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
        hisaab: str | None = None,
    ) -> list[ExpenseSummary]:
        """List expenses. ``hisaab`` may be "pending" or "shared" to filter by
        whether the expense has been told to everyone in it."""
        where, params = _date_clause("e.expense_date", start, end)
        clauses = [where] if where else []
        owner_sql, owner_params = self._owner_only_sql()
        if hisaab in ("pending", "shared"):
            settled = f"(e.hisaab_done = 1 OR {owner_sql})"
            clauses.append(settled if hisaab == "shared" else f"NOT {settled}")
            params.extend(owner_params)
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
                "(e.description LIKE ? OR e.notes LIKE ? OR p.name LIKE ? OR EXISTS ("
                "SELECT 1 FROM expense_shares ss JOIN participants sp ON sp.id = ss.participant_id "
                "WHERE ss.expense_id = e.id AND sp.name LIKE ?))"
            )
            params.extend([term, term, term, term])
        where_sql = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        order_sql = SORT_OPTIONS.get(sort, SORT_OPTIONS["date_desc"])
        limit_sql = ""
        if limit is not None:
            limit_sql = " LIMIT ?"
            params.append(int(limit))
        share_sql = "NULL AS participant_share, "
        select_params: list = []
        if participant_id is not None:
            share_sql = (
                "COALESCE((SELECT ps.share_paise FROM expense_shares ps "
                "WHERE ps.expense_id = e.id AND ps.participant_id = ?), 0) AS participant_share, "
            )
            select_params.append(participant_id)
        share_sql += f"{owner_sql} AS owner_only, "
        select_params.extend(owner_params)
        rows = self.db.conn.execute(
            "SELECT e.id, e.description, e.amount_paise, e.expense_date, "
            "e.payer_id, e.notes, e.split_type, e.credit_card_id, e.hisaab_done, e.charges_paise, "
            "p.name AS payer_name, COALESCE(c.name, 'Savings account') AS payment_name, "
            + share_sql +
            "(SELECT group_concat(name, ', ') FROM (SELECT sp.name FROM expense_shares ss "
            "JOIN participants sp ON sp.id = ss.participant_id WHERE ss.expense_id = e.id "
            "ORDER BY lower(sp.name))) AS participant_names, "
            "(SELECT COUNT(*) FROM expense_shares s WHERE s.expense_id = e.id) "
            "AS shares_count "
            "FROM expenses e JOIN participants p ON p.id = e.payer_id "
            "LEFT JOIN credit_cards c ON c.id = e.credit_card_id"
            f"{where_sql} ORDER BY {order_sql}{limit_sql}",
            select_params + params,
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
                participant_names=r["participant_names"] or "",
                credit_card_id=r["credit_card_id"],
                payment_name=r["payment_name"],
                participant_share_paise=r["participant_share"],
                hisaab_done=bool(r["hisaab_done"]),
                owner_only=bool(r["owner_only"]),
                charges_paise=r["charges_paise"],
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
        credit_card_id: int | None,
        allowed_archived_card: int | None = None,
        charges: dict[int, int] | None = None,
        charges_split: str = "equal",
    ) -> dict:
        if credit_card_id is not None:
            if type(credit_card_id) is not int:
                raise ValidationError("Choose a valid credit card.")
            card = self.db.conn.execute("SELECT active FROM credit_cards WHERE id = ?", (credit_card_id,)).fetchone()
            if card is None or (not card["active"] and credit_card_id != allowed_archived_card):
                raise ValidationError("Choose an active credit card.")
        clean_description = " ".join(str(description).split())
        if not clean_description:
            raise ValidationError("Description cannot be empty.")
        if len(clean_description) > 200:
            raise ValidationError("Description is too long (max 200 characters).")
        if (
            not isinstance(amount_paise, int)
            or isinstance(amount_paise, bool)
            or not 0 < amount_paise <= 2**63 - 1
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
        if charges_split not in ("equal", "proportional"):
            raise ValidationError("Invalid charges split.")
        normalized_charges: dict[int, int] = {}
        for participant_id, charge in (charges or {}).items():
            if participant_id not in normalized_shares:
                raise ValidationError("Charges can only go to people sharing the expense.")
            if not isinstance(charge, int) or isinstance(charge, bool):
                raise ValidationError("Each charge must be a whole number of paise.")
            normalized_charges[participant_id] = charge
        charges_paise = sum(normalized_charges.values())
        if not 0 <= charges_paise < amount_paise:
            raise ValidationError("Extra charges must be zero or more and less than the amount.")
        if any(normalized_shares[pid] < charge for pid, charge in normalized_charges.items()):
            raise ValidationError("Extra charges cannot be more than a person's share.")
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
            "credit_card_id": credit_card_id,
            "charges": normalized_charges,
            "charges_paise": charges_paise,
            "charges_split": charges_split,
        }
