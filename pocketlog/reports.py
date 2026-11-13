from __future__ import annotations

from calendar import monthrange
from datetime import date, timedelta

from .balances import build_balance_rows, minimal_transfers
from .db import Database
from .cards import CardRepository
from .errors import ValidationError
from .expenses import ExpenseRepository
from .models import (
    BalanceRow,
    ParticipantPeriodRow,
    Period,
    PeriodReport,
    Transfer,
)
from .participants import ParticipantRepository
from .settlements import SettlementRepository

THIS_MONTH = "this_month"
PREVIOUS_MONTH = "previous_month"
SELECTED_MONTH = "selected_month"
THIS_YEAR = "this_year"
CUSTOM = "custom"
ALL_TIME = "all_time"

PRESET_LABELS = {
    THIS_MONTH: "This month",
    PREVIOUS_MONTH: "Previous month",
    SELECTED_MONTH: "Selected month",
    THIS_YEAR: "This year",
    CUSTOM: "Custom range",
    ALL_TIME: "All time",
}


def month_bounds(year: int, month: int) -> tuple[date, date]:
    if not 1 <= month <= 12:
        raise ValidationError("Month must be between 1 and 12.")
    return date(year, month, 1), date(year, month, monthrange(year, month)[1])


def _previous_month(today: date) -> tuple[int, int]:
    if today.month == 1:
        return today.year - 1, 12
    return today.year, today.month - 1


def resolve_period(
    preset: str,
    *,
    today: date | None = None,
    year: int | None = None,
    month: int | None = None,
    custom_start: date | None = None,
    custom_end: date | None = None,
) -> Period:
    """Turn a named preset into an inclusive date range."""
    today = today or date.today()
    if preset == THIS_MONTH:
        start, end = month_bounds(today.year, today.month)
        return Period(f"This month ({start:%b %Y})", start, end)
    if preset == PREVIOUS_MONTH:
        start, end = month_bounds(*_previous_month(today))
        return Period(f"Previous month ({start:%b %Y})", start, end)
    if preset == SELECTED_MONTH:
        start, end = month_bounds(year or today.year, month or today.month)
        return Period(f"{start:%B %Y}", start, end)
    if preset == THIS_YEAR:
        return Period(f"This year ({today.year})", date(today.year, 1, 1), date(today.year, 12, 31))
    if preset == ALL_TIME:
        return Period("All time", None, None)
    if preset == CUSTOM:
        if custom_start is None or custom_end is None:
            raise ValidationError("Choose both a start and end date.")
        if custom_start > custom_end:
            raise ValidationError("The start date must be on or before the end date.")
        return Period(
            f"{custom_start:%d %b %Y} – {custom_end:%d %b %Y}",
            custom_start,
            custom_end,
        )
    raise ValidationError("Unknown date filter.")


class ReportService:
    """Builds dashboard, balance and report data from repositories."""

    def __init__(self, db: Database):
        self.db = db
        self.cards = CardRepository(db)
        self.participants = ParticipantRepository(db)
        self.expenses = ExpenseRepository(db)
        self.settlements = SettlementRepository(db)

    def period_report(
        self,
        period: Period,
        participant_id: int | None = None,
        search: str | None = None,
        sort: str = "date_desc",
        recent_limit: int = 10,
    ) -> PeriodReport:
        participants = self.participants.list_all()
        expenses = self.expenses.list_expenses(
            start=period.start,
            end=period.end,
            participant_id=participant_id,
            search=search,
            sort=sort,
        )
        paid = self.expenses.paid_totals(period.start, period.end)
        shares = self.expenses.share_totals(period.start, period.end)
        total = sum(item.amount_paise for item in expenses)

        opening: dict[int, int] = {p.id: 0 for p in participants}
        if period.start is not None:
            paid_before = self.expenses.paid_totals(
                end=period.start, end_exclusive=True
            )
            shares_before = self.expenses.share_totals(
                end=period.start, end_exclusive=True
            )
            sent_before = self.settlements.sent_totals(
                end=period.start, end_exclusive=True
            )
            received_before = self.settlements.received_totals(
                end=period.start, end_exclusive=True
            )
            opening_rows = build_balance_rows(
                participants, paid_before, shares_before, sent_before, received_before
            )
            opening = {row.participant_id: row.net_paise for row in opening_rows}

        paid_through = self.expenses.paid_totals(end=period.end)
        shares_through = self.expenses.share_totals(end=period.end)
        sent_through = self.settlements.sent_totals(end=period.end)
        received_through = self.settlements.received_totals(end=period.end)
        closing_rows = build_balance_rows(
            participants, paid_through, shares_through, sent_through, received_through
        )
        closing = {row.participant_id: row.net_paise for row in closing_rows}

        rows: list[ParticipantPeriodRow] = []
        for participant in participants:
            if participant_id is not None and participant.id != participant_id:
                continue
            paid_paise = int(paid.get(participant.id, 0))
            share_paise = int(shares.get(participant.id, 0))
            rows.append(
                ParticipantPeriodRow(
                    participant_id=participant.id,
                    name=participant.name,
                    active=participant.active,
                    paid_paise=paid_paise,
                    share_paise=share_paise,
                    net_period_paise=paid_paise - share_paise,
                    opening_paise=int(opening.get(participant.id, 0)),
                    closing_paise=int(closing.get(participant.id, 0)),
                )
            )

        recent = self.expenses.list_expenses(
            start=period.start,
            end=period.end,
            participant_id=participant_id,
            search=search,
            sort="date_desc",
            limit=recent_limit,
        )
        return PeriodReport(
            period=period,
            total_paise=total,
            expense_count=len(expenses),
            rows=rows,
            recent_expenses=recent,
            expenses=expenses,
            suggestions=minimal_transfers(closing_rows),
            closing_balances=closing,
            participant_id=participant_id,
        )

    def balance_report(
        self,
        as_of: date | None = None,
        include_inactive: bool = True,
    ) -> tuple[list[BalanceRow], list[Transfer]]:
        participants = self.participants.list_all()
        paid = self.expenses.paid_totals(end=as_of)
        shares = self.expenses.share_totals(end=as_of)
        sent = self.settlements.sent_totals(end=as_of)
        received = self.settlements.received_totals(end=as_of)
        rows = build_balance_rows(participants, paid, shares, sent, received)
        if not include_inactive:
            active_ids = {p.id for p in participants if p.active}
            rows = [row for row in rows if row.participant_id in active_ids]
        transfers = minimal_transfers(rows)
        return rows, transfers


def default_custom_range(today: date | None = None) -> tuple[date, date]:
    today = today or date.today()
    return today - timedelta(days=30), today
