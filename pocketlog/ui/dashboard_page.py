from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QPushButton,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..models import PeriodReport
from ..money import format_inr
from ..reports import ReportService
from .messages import show_message
from .period_filter import PeriodFilterWidget
from .sections import collapsible_section
from .widgets import (
    DataBus,
    clear_table,
    configure_table,
    display_date,
    empty_label,
    make_item,
    make_scroll_page,
    money_item,
    page_header,
    stat_card,
)


class DashboardPage(QWidget):
    add_expense_requested = Signal()

    def __init__(self, service: ReportService, bus: DataBus, parent=None):
        super().__init__(parent)
        self.service = service
        self.bus = bus
        self._last_report: PeriodReport | None = None

        scroll, body, layout = make_scroll_page()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        header, _ = page_header(
            "Dashboard",
            "A quick view of spending, balances and recent activity for the selected period.",
        )
        header_row = QHBoxLayout()
        header_row.addWidget(header, 1)
        add_button = QPushButton("+  Add expense")
        add_button.setObjectName("primary")
        add_button.clicked.connect(self.add_expense_requested.emit)
        header_row.addWidget(add_button)
        layout.addLayout(header_row)

        self.filter = PeriodFilterWidget(service.participants.list_all())
        self.filter.applied.connect(self.refresh)
        layout.addWidget(self.filter)

        stats = QHBoxLayout()
        stats.setSpacing(12)
        total_card, self.total_value, self.total_hint = stat_card(
            "Total expenses", "Selected period"
        )
        count_card, self.count_value, self.count_hint = stat_card(
            "Expenses", "Number recorded"
        )
        receive_card, self.receive_value, receive_hint = stat_card(
            "To receive", "Outstanding balance"
        )
        pay_card, self.pay_value, pay_hint = stat_card(
            "To pay", "Outstanding balance"
        )
        for card in (total_card, count_card, receive_card, pay_card):
            stats.addWidget(card, 1)
        layout.addLayout(stats)
        self.payment_summary = QLabel()
        self.payment_summary.setObjectName("sectionTitle")
        self.payment_summary.setWordWrap(True)
        layout.addWidget(self.payment_summary)

        middle = QVBoxLayout()
        middle.setSpacing(12)

        summary_card, summary_layout = collapsible_section("dashboard.summary", "Participant summary")
        self.summary_hint = QLabel(
            "Period amounts cover only the selected dates; opening and closing "
            "balances include earlier history."
        )
        self.summary_hint.setObjectName("muted")
        self.summary_hint.setWordWrap(True)
        summary_layout.addWidget(self.summary_hint)
        self.summary_table = QTableWidget()
        configure_table(
            self.summary_table,
            ["Participant", "Paid", "Share", "Net activity", "Opening", "Closing"],
        )
        summary_layout.addWidget(self.summary_table)
        summary_card.add_table(self.summary_table)
        self.summary_empty = empty_label("No participants yet. Add people in Settings.")
        self.summary_empty.setVisible(False)
        summary_layout.addWidget(self.summary_empty)
        middle.addWidget(summary_card)

        settle_card, settle_layout = collapsible_section("dashboard.owes", "Who owes whom")
        settle_hint = QLabel(
            "Group-wide suggested payments using all history through the period end."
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
        middle.addWidget(settle_card)
        layout.addLayout(middle)

        recent_card, recent_layout = collapsible_section("dashboard.recent", "Recent expenses")
        self.recent_table = QTableWidget()
        configure_table(self.recent_table, ["Date", "Description", "Amount", "Paid by"])
        recent_header = self.recent_table.horizontalHeader()
        recent_header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        recent_header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        recent_header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        recent_layout.addWidget(self.recent_table)
        recent_card.add_table(self.recent_table)
        self.recent_empty = empty_label("No expenses recorded for this period.")
        self.recent_empty.setVisible(False)
        recent_layout.addWidget(self.recent_empty)
        layout.addWidget(recent_card)
        layout.addStretch(1)

        self.bus.changed.connect(self.refresh)

    def refresh(self) -> None:
        self.filter.refresh_participants(self.service.participants.list_all())
        try:
            period = self.filter.period()
        except ValidationError as exc:
            show_message(self, "Invalid filter", str(exc))
            return
        participant_id = self.filter.participant_id()
        report = self.service.period_report(period, participant_id=participant_id)
        self._last_report = report

        savings = sum(e.amount_paise for e in report.expenses if e.credit_card_id is None)
        credit = report.total_paise - savings
        self.payment_summary.setText(f"Savings account  {format_inr(savings)}   ·   Credit cards  {format_inr(credit)}")
        self.total_value.setText(format_inr(report.total_paise))
        self.total_hint.setText(period.label)
        self.count_value.setText(str(report.expense_count))
        pending = self.service.expenses.pending_hisaab_count()
        self.count_hint.setText(
            f"{period.label} · {pending} hisaab pending" if pending else period.label
        )
        receivable = sum(r.closing_paise for r in report.rows if r.closing_paise > 0)
        payable = -sum(r.closing_paise for r in report.rows if r.closing_paise < 0)
        self.receive_value.setText(format_inr(receivable))
        self.pay_value.setText(format_inr(payable))

        self.summary_table.setRowCount(len(report.rows))
        for row_index, row in enumerate(report.rows):
            name_color = None if row.active else "#767676"
            self.summary_table.setItem(
                row_index, 0, make_item(participant_label_like(row), color=name_color)
            )
            self.summary_table.setItem(row_index, 1, money_item(row.paid_paise))
            self.summary_table.setItem(row_index, 2, money_item(row.share_paise))
            self.summary_table.setItem(
                row_index, 3, money_item(row.net_period_paise, show_sign=True)
            )
            self.summary_table.setItem(
                row_index, 4, money_item(row.opening_paise, show_sign=True)
            )
            closing_item = money_item(row.closing_paise, show_sign=True)
            font = closing_item.font()
            font.setBold(True)
            closing_item.setFont(font)
            self.summary_table.setItem(row_index, 5, closing_item)
        self.summary_empty.setVisible(not report.rows)

        self.settle_table.setRowCount(len(report.suggestions))
        for row_index, transfer in enumerate(report.suggestions):
            self.settle_table.setItem(row_index, 0, make_item(transfer.from_name))
            self.settle_table.setItem(row_index, 1, make_item(transfer.to_name))
            self.settle_table.setItem(
                row_index, 2, money_item(transfer.amount_paise)
            )
        self.settle_table.setVisible(bool(report.suggestions))
        self.settle_empty.setVisible(not report.suggestions)

        self.recent_table.setRowCount(len(report.recent_expenses))
        for row_index, expense in enumerate(report.recent_expenses):
            self.recent_table.setItem(
                row_index, 0, make_item(display_date(expense.expense_date))
            )
            description = make_item(
                expense.description, tooltip=expense.notes or expense.description
            )
            self.recent_table.setItem(row_index, 1, description)
            self.recent_table.setItem(row_index, 2, money_item(expense.amount_paise))
            self.recent_table.setItem(row_index, 3, make_item(expense.payer_name))
        self.recent_empty.setVisible(not report.recent_expenses)
        self.recent_table.setVisible(bool(report.recent_expenses))


def participant_label_like(row) -> str:
    return row.name if row.active else f"{row.name} (inactive)"
