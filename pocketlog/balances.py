from __future__ import annotations

from .errors import ValidationError
from .models import BalanceRow, Participant, Transfer


def build_balance_rows(
    participants: list[Participant],
    paid: dict[int, int],
    shares: dict[int, int],
    sent: dict[int, int],
    received: dict[int, int],
) -> list[BalanceRow]:
    """Combine paid/shares/settlements into net balances.

    net = paid - share + settlements sent - settlements received.
    Positive means the participant should receive money.
    """
    rows = []
    for participant in participants:
        paid_paise = int(paid.get(participant.id, 0))
        share_paise = int(shares.get(participant.id, 0))
        sent_paise = int(sent.get(participant.id, 0))
        received_paise = int(received.get(participant.id, 0))
        net = paid_paise - share_paise + sent_paise - received_paise
        rows.append(
            BalanceRow(
                participant_id=participant.id,
                name=participant.name,
                active=participant.active,
                paid_paise=paid_paise,
                share_paise=share_paise,
                sent_paise=sent_paise,
                received_paise=received_paise,
                net_paise=net,
            )
        )
    return rows


def minimal_transfers(rows: list[BalanceRow]) -> list[Transfer]:
    """Suggest settlements using a deterministic greedy matching.

    Creditors are matched with debtors largest-first. Every transfer is
    between one debtor and one creditor, and net balances are unchanged.
    The number of suggested payments is at most (participants - 1).
    """
    total = sum(row.net_paise for row in rows)
    if total != 0:
        raise ValidationError("Balances are inconsistent and do not sum to zero.")

    creditors = [
        [row.participant_id, row.name, row.net_paise]
        for row in rows
        if row.net_paise > 0
    ]
    debtors = [
        [row.participant_id, row.name, -row.net_paise]
        for row in rows
        if row.net_paise < 0
    ]
    creditors.sort(key=lambda item: (-item[2], item[1].lower(), item[0]))
    debtors.sort(key=lambda item: (-item[2], item[1].lower(), item[0]))

    transfers: list[Transfer] = []
    creditor_index = 0
    debtor_index = 0
    while creditor_index < len(creditors) and debtor_index < len(debtors):
        creditor = creditors[creditor_index]
        debtor = debtors[debtor_index]
        amount = min(creditor[2], debtor[2])
        if amount > 0:
            transfers.append(
                Transfer(
                    from_participant_id=debtor[0],
                    from_name=debtor[1],
                    to_participant_id=creditor[0],
                    to_name=creditor[1],
                    amount_paise=amount,
                )
            )
        creditor[2] -= amount
        debtor[2] -= amount
        if creditor[2] == 0:
            creditor_index += 1
        if debtor[2] == 0:
            debtor_index += 1
    return transfers
