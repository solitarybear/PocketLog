from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class Participant:
    id: int
    name: str
    active: bool


@dataclass(frozen=True)
class Share:
    participant_id: int
    participant_name: str
    share_paise: int
    # Part of share_paise that is extra charges (delivery / convenience fee).
    charge_paise: int = 0


@dataclass(frozen=True)
class Expense:
    id: int
    description: str
    amount_paise: int
    expense_date: date
    payer_id: int
    payer_name: str
    notes: str
    split_type: str
    shares: tuple[Share, ...] = field(default_factory=tuple)
    credit_card_id: int | None = None
    payment_name: str = "Savings account"
    hisaab_done: bool = False
    charges_paise: int = 0
    charges_split: str = "equal"


@dataclass(frozen=True)
class ExpenseSummary:
    id: int
    description: str
    amount_paise: int
    expense_date: date
    payer_id: int
    payer_name: str
    notes: str
    split_type: str
    shares_count: int
    participant_names: str = ""
    credit_card_id: int | None = None
    payment_name: str = "Savings account"
    # Filled only when the list is filtered to one participant.
    participant_share_paise: int | None = None
    # "Hisaab shared": everyone in the expense has been told about it.
    hisaab_done: bool = False
    # True when the owner paid and is the only sharer, so nobody needs telling.
    owner_only: bool = False
    charges_paise: int = 0

    @property
    def hisaab_settled(self) -> bool:
        return self.hisaab_done or self.owner_only

    def participant_net_paise(self, participant_id: int) -> int | None:
        """Paid minus own share for the filtered participant (positive = owed to them)."""
        if self.participant_share_paise is None:
            return None
        paid = self.amount_paise if self.payer_id == participant_id else 0
        return paid - self.participant_share_paise


@dataclass(frozen=True)
class Settlement:
    id: int
    from_participant_id: int
    from_name: str
    to_participant_id: int
    to_name: str
    amount_paise: int
    settlement_date: date
    notes: str


@dataclass(frozen=True)
class BalanceRow:
    participant_id: int
    name: str
    active: bool
    paid_paise: int
    share_paise: int
    sent_paise: int
    received_paise: int
    net_paise: int


@dataclass(frozen=True)
class Transfer:
    from_participant_id: int
    from_name: str
    to_participant_id: int
    to_name: str
    amount_paise: int


@dataclass(frozen=True)
class Period:
    label: str
    start: date | None
    end: date | None


@dataclass(frozen=True)
class ParticipantPeriodRow:
    participant_id: int
    name: str
    active: bool
    paid_paise: int
    share_paise: int
    net_period_paise: int
    opening_paise: int
    closing_paise: int


@dataclass
class PeriodReport:
    period: Period
    total_paise: int
    expense_count: int
    rows: list[ParticipantPeriodRow]
    recent_expenses: list[ExpenseSummary]
    expenses: list[ExpenseSummary]
    suggestions: list[Transfer]
    closing_balances: dict[int, int]
    participant_id: int | None = None
