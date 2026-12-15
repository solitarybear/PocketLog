"""Small pop-up that shows who is in one expense and how much each owes.

Opened from the drop-down arrow at the right end of every row on the
Expenses page, so you can read everyone's share without opening the expense
or filtering by person.
"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (
    QFrame,
    QHeaderView,
    QLabel,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..models import Expense
from ..money import format_inr
from .widgets import configure_table, display_date, make_item, participant_net_item


def share_rows(expense: Expense) -> list[tuple[str, int, int, int]]:
    """(name, share, paid, net) for everyone in the expense, payer included."""
    rows = []
    payer_seen = False
    for share in sorted(expense.shares, key=lambda s: s.participant_name.lower()):
        paid = expense.amount_paise if share.participant_id == expense.payer_id else 0
        payer_seen = payer_seen or share.participant_id == expense.payer_id
        rows.append((share.participant_name, share.share_paise, paid, paid - share.share_paise))
    if not payer_seen:
        rows.append((expense.payer_name, 0, expense.amount_paise, expense.amount_paise))
    return rows


class ExpenseSharesPopup(QFrame):
    """Frameless pop-up listing each person's share; closes on any outside click."""

    def __init__(self, expense: Expense, settled: bool, owner_only: bool, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.Popup)
        self.setObjectName("sharesPopup")
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(8)

        title = QLabel(f"{expense.description} · {format_inr(expense.amount_paise)}")
        title.setObjectName("sectionTitle")
        layout.addWidget(title)
        meta = QLabel(
            f"{display_date(expense.expense_date)} · Paid by {expense.payer_name} "
            f"· {expense.payment_name} · {expense.split_type.title()} split"
            + (f" · {format_inr(expense.charges_paise)} extra charges" if expense.charges_paise else "")
        )
        meta.setObjectName("muted")
        layout.addWidget(meta)

        rows = share_rows(expense)
        self.table = QTableWidget()
        # With extra charges each share reads cost + charges = total.
        charges = {s.participant_name: s.charge_paise for s in expense.shares}
        with_charges = bool(expense.charges_paise)
        headers = ["Person", "Cost", "Charges", "Total", "Paid", "Net"] if with_charges else [
            "Person", "Share", "Paid", "Net"]
        configure_table(self.table, headers, stretch_last=False)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.setRowCount(len(rows))
        for row, (name, share, paid, net) in enumerate(rows):
            items = [make_item(name)]
            if with_charges:
                charge = charges.get(name, 0)
                items += [
                    make_item(format_inr(share - charge), align_right=True),
                    make_item(format_inr(charge), align_right=True),
                ]
            items += [
                make_item(format_inr(share), align_right=True, bold=True),
                make_item(format_inr(paid), align_right=True),
                participant_net_item(net, paid, share, name),
            ]
            for column, item in enumerate(items):
                self.table.setItem(row, column, item)
        self.table.setMinimumHeight(0)
        height = self.table.horizontalHeader().sizeHint().height() + 4
        height += sum(self.table.rowHeight(r) for r in range(len(rows)))
        self.table.setFixedHeight(min(height, 420))
        self.table.setMinimumWidth(600 if with_charges else 440)
        layout.addWidget(self.table)

        if owner_only:
            status = "Hisaab: only you are in this expense, nothing to share."
        elif settled:
            status = "Hisaab shared with everyone."
        else:
            status = "Hisaab not shared yet."
        note = QLabel(status + "  Green + is owed money, red − owes money.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        layout.addWidget(note)

    def show_at(self, anchor: QPoint) -> None:
        """Show with the top-right corner at ``anchor`` (global), kept on screen."""
        self.adjustSize()
        pos = QPoint(anchor.x() - self.width(), anchor.y())
        screen = self.screen().availableGeometry() if self.screen() else None
        if screen is not None:
            pos.setX(max(screen.left(), min(pos.x(), screen.right() - self.width())))
            if pos.y() + self.height() > screen.bottom():
                pos.setY(max(screen.top(), anchor.y() - self.height() - 46))
        self.move(pos)
        self.show()
