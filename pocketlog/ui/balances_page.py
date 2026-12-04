from __future__ import annotations

from PySide6.QtCore import QDate, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QDateEdit,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..money import format_inr
from ..reports import ReportService
from .sections import collapsible_section
from .widgets import configure_date_edit
from .widgets import (
    DataBus,
    clear_table,
    configure_table,
    empty_label,
    make_item,
    make_scroll_page,
    money_item,
    page_header,
    stat_card,
)


class BalancesPage(QWidget):
    record_settlement_requested = Signal()

    def __init__(self, service: ReportService, bus: DataBus, parent=None):
        super().__init__(parent)
        self.service = service
        self.bus = bus

        scroll, body, layout = make_scroll_page()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        header, _ = page_header(
            "Balances",
            "Positive balances mean money is owed to that person; negative balances mean they owe money.",
        )
        layout.addWidget(header)

        controls_row = QHBoxLayout()
        controls_row.setSpacing(8)
        controls_row.addWidget(QLabel("Balances as of"))
        self.date_edit = QDateEdit(QDate.currentDate())
        configure_date_edit(self.date_edit)
        self.all_time_check = QCheckBox("All time")
        self.all_time_check.setChecked(True)
        self.refresh_button = QPushButton("Refresh")
        self.refresh_button.setObjectName("secondary")
        self.settle_button = QPushButton("+  Record settlement")
        self.settle_button.setObjectName("primary")
        controls_row.addWidget(self.date_edit)
        controls_row.addWidget(self.all_time_check)
        controls_row.addWidget(self.refresh_button)
        controls_row.addStretch(1)
        controls_row.addWidget(self.settle_button)
        layout.addLayout(controls_row)
        self._update_controls()

        stats = QHBoxLayout()
        stats.setSpacing(12)
        receive_card, self.receive_value, receive_hint = stat_card(
            "Total to receive", "Across participants with positive balances"
        )
        pay_card, self.pay_value, pay_hint = stat_card(
            "Total to pay", "Across participants with negative balances"
        )
        people_card, self.people_value, people_hint = stat_card(
            "Open balances", "Participants who are not settled"
        )
        for card in (receive_card, pay_card, people_card):
            stats.addWidget(card, 1)
        layout.addLayout(stats)

        balance_card, balance_layout = collapsible_section("balances.net", "Net balances")
        self.balance_table = QTableWidget()
        configure_table(
            self.balance_table,
            ["Participant", "Paid", "Share", "Settlements sent", "Received", "Net balance"],
        )
        balance_layout.addWidget(self.balance_table)
        balance_card.add_table(self.balance_table)
        self.balance_empty = empty_label("No participants yet. Add people in Settings.")
        self.balance_empty.setVisible(False)
        balance_layout.addWidget(self.balance_empty)
        layout.addWidget(balance_card)

        settle_card, settle_layout = collapsible_section("balances.owes", "Who owes whom")
        settle_hint = QLabel(
            "These suggested payments settle every balance with as few transfers as practical. "
            "Recording them never changes the original expenses."
        )
        settle_hint.setObjectName("muted")
        settle_hint.setWordWrap(True)
        settle_layout.addWidget(settle_hint)
        self.settle_table = QTableWidget()
        configure_table(self.settle_table, ["From", "To", "Amount"])
        settle_layout.addWidget(self.settle_table)
        settle_card.add_table(self.settle_table)
        self.settle_empty = empty_label("Everyone is settled up.")
        self.settle_empty.setVisible(False)
        settle_layout.addWidget(self.settle_empty)
        layout.addWidget(settle_card)
        layout.addStretch(1)

        self.refresh_button.clicked.connect(self.refresh)
        self.all_time_check.toggled.connect(self._update_controls)
        self.all_time_check.toggled.connect(self.refresh)
        self.settle_button.clicked.connect(self.record_settlement_requested.emit)
        self.bus.changed.connect(self.refresh)
        self.refresh()

    def _update_controls(self) -> None:
        self.date_edit.setEnabled(not self.all_time_check.isChecked())

    def refresh(self) -> None:
        as_of = None if self.all_time_check.isChecked() else self.date_edit.date().toPython()
        rows, transfers = self.service.balance_report(as_of=as_of)
        visible_rows = [
            row
            for row in rows
            if row.active
            or row.paid_paise
            or row.share_paise
            or row.sent_paise
            or row.received_paise
            or row.net_paise
        ]
        receivable = sum(row.net_paise for row in visible_rows if row.net_paise > 0)
        payable = -sum(row.net_paise for row in visible_rows if row.net_paise < 0)
        self.receive_value.setText(format_inr(receivable))
        self.pay_value.setText(format_inr(payable))
        self.people_value.setText(
            str(sum(1 for row in visible_rows if row.net_paise != 0))
        )

        clear_table(self.balance_table)
        self.balance_table.setRowCount(len(visible_rows))
        for index, row in enumerate(visible_rows):
            name = row.name if row.active else f"{row.name} (inactive)"
            self.balance_table.setItem(index, 0, make_item(name))
            self.balance_table.setItem(index, 1, money_item(row.paid_paise))
            self.balance_table.setItem(index, 2, money_item(row.share_paise))
            self.balance_table.setItem(index, 3, money_item(row.sent_paise))
            self.balance_table.setItem(index, 4, money_item(row.received_paise))
            net_item = money_item(row.net_paise, show_sign=True)
            font = net_item.font()
            font.setBold(True)
            net_item.setFont(font)
            self.balance_table.setItem(index, 5, net_item)
        self.balance_empty.setVisible(not visible_rows)

        clear_table(self.settle_table)
        self.settle_table.setRowCount(len(transfers))
        for index, transfer in enumerate(transfers):
            self.settle_table.setItem(index, 0, make_item(transfer.from_name))
            self.settle_table.setItem(index, 1, make_item(transfer.to_name))
            self.settle_table.setItem(index, 2, money_item(transfer.amount_paise))
        self.settle_table.setVisible(bool(transfers))
        self.settle_empty.setVisible(not transfers)
