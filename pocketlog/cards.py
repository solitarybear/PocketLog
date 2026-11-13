from __future__ import annotations

import sqlite3
from datetime import date

from .db import Database
from .errors import NotFoundError, ValidationError
from .expenses import as_date


class CardRepository:
    """Card repayments are transfers, never shared expenses or settlements."""

    def __init__(self, db: Database):
        self.db = db

    def save(self, name: str, card_id: int | None = None) -> int:
        name = " ".join(name.split())
        if not name or len(name) > 80:
            raise ValidationError("Enter a card name of 1–80 characters.")
        try:
            with self.db.transaction() as conn:
                if card_id is None:
                    return int(conn.execute("INSERT INTO credit_cards(name) VALUES (?)", (name,)).lastrowid)
                if conn.execute("UPDATE credit_cards SET name = ? WHERE id = ?", (name, card_id)).rowcount == 0:
                    raise NotFoundError("Card not found.")
                return card_id
        except sqlite3.IntegrityError as exc:
            raise ValidationError("A card with this name already exists.") from exc

    def set_active(self, card_id: int, active: bool) -> None:
        with self.db.transaction() as conn:
            if conn.execute("UPDATE credit_cards SET active = ? WHERE id = ?", (int(active), card_id)).rowcount == 0:
                raise NotFoundError("Card not found.")

    def list(self):
        return self.db.conn.execute(
            "SELECT c.*, COALESCE((SELECT SUM(amount_paise) FROM expenses e "
            "WHERE e.credit_card_id = c.id), 0) AS spent_paise, "
            "COALESCE((SELECT SUM(amount_paise) FROM card_payments p "
            "WHERE p.credit_card_id = c.id), 0) AS repaid_paise "
            "FROM credit_cards c ORDER BY lower(c.name)"
        ).fetchall()

    def add_payment(self, card_id: int, amount_paise: int, payment_date: date | str, notes: str = "") -> int:
        if type(amount_paise) is not int or not 0 < amount_paise <= 2**63 - 1:
            raise ValidationError("Payment must be a positive whole number of paise.")
        if type(card_id) is not int or self.db.conn.execute("SELECT 1 FROM credit_cards WHERE id = ?", (card_id,)).fetchone() is None:
            raise ValidationError("Select a valid credit card.")
        with self.db.transaction() as conn:
            return int(conn.execute(
                "INSERT INTO card_payments(credit_card_id, amount_paise, payment_date, notes) VALUES (?, ?, ?, ?)",
                (card_id, amount_paise, as_date(payment_date).isoformat(), str(notes or "").strip()[:2000]),
            ).lastrowid)

    def payments(self, card_id: int | None = None):
        return self.db.conn.execute(
            "SELECT p.*, c.name AS card_name FROM card_payments p "
            "JOIN credit_cards c ON c.id = p.credit_card_id "
            "WHERE (? IS NULL OR p.credit_card_id = ?) ORDER BY p.payment_date DESC, p.id DESC",
            (card_id, card_id),
        ).fetchall()

    def delete_payment(self, payment_id: int) -> None:
        with self.db.transaction() as conn:
            if conn.execute("DELETE FROM card_payments WHERE id = ?", (payment_id,)).rowcount == 0:
                raise NotFoundError("Payment not found.")
