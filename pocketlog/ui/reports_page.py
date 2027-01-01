from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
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
    participant_net_item,
    stat_card,
)


class ReportsPage(QWidget):
    def __init__(self, service: ReportService, bus: DataBus, parent=None):
        super().__init__(parent)
        self.service = service
        self.bus = bus

        scroll, body, layout = make_scroll_page()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)

        header, _ = page_header(
            "Reports",
            "Analyse a period, see amounts carried over from earlier, and list every "
            "expense behind the numbers.",
        )
        layout.addWidget(header)

        self.filter = PeriodFilterWidget(service.participants.list_all())
        self.filter.applied.connect(self.refresh)
        layout.addWidget(self.filter)

        stats = QHBoxLayout()
        stats.setSpacing(12)
        total_card, self.total_value, self.total_hint = stat_card(
            "Period spending", "Expenses dated in the period"
        )
        count_card, self.count_value, self.count_hint = stat_card(
            "Expenses", "Number in the period"
        )
        receive_card, self.receive_value, receive_hint = stat_card(
            "Closing receivable", "As of period end"
        )
        pay_card, self.pay_value, pay_hint = stat_card(
            "Closing payable", "As of period end"
        )
        for card in (total_card, count_card, receive_card, pay_card):
            stats.addWidget(card, 1)
        layout.addLayout(stats)
        self.payment_summary = QLabel()
        self.payment_summary.setObjectName("sectionTitle")
        self.payment_summary.setWordWrap(True)
        layout.addWidget(self.payment_summary)
        payment_card, payment_layout = collapsible_section("reports.payment", "Spending by payment method")
        self.payment_table = QTableWidget()
        configure_table(self.payment_table, ["Payment method", "Expenses", "Period spending"])
        payment_layout.addWidget(self.payment_table)
        payment_card.add_table(self.payment_table)
        self.payment_empty = empty_label("No spending in this period.")
        self.payment_empty.setVisible(False)
        payment_layout.addWidget(self.payment_empty)
        layout.addWidget(payment_card)

        participants_card, participants_layout = collapsible_section("reports.summary", "Participant summary")
        note = QLabel(
            "Paid, share and net activity are limited to the selected period. "
            "Opening is the balance before the period starts; closing includes all "
            "expenses and settlements through the period end."
        )
        note.setObjectName("muted")
        note.setWordWrap(True)
        participants_layout.addWidget(note)
        self.participant_table = QTableWidget()
        configure_table(
            self.participant_table,
            ["Participant", "Paid (period)", "Share (period)", "Net activity", "Opening", "Closing"],
        )
        participants_layout.addWidget(self.participant_table)
        participants_card.add_table(self.participant_table)
        self.participant_empty = empty_label("No participants yet. Add people in Settings.")
        self.participant_empty.setVisible(False)
        participants_layout.addWidget(self.participant_empty)
        layout.addWidget(participants_card)

        settle_card, settle_layout = collapsible_section("reports.owes", "Settlement suggestions at period end")
        settle_hint = QLabel(
            "Group-wide suggested transfers using all balances through the period end."
        )
        settle_hint.setObjectName("muted")
        settle_layout.addWidget(settle_hint)
        self.settle_table = QTableWidget()
        configure_table(self.settle_table, ["From", "To", "Amount"])
        settle_layout.addWidget(self.settle_table)
        settle_card.add_table(self.settle_table)
        self.settle_empty = empty_label("Everyone is settled up at this date.")
        self.settle_empty.setVisible(False)
        settle_layout.addWidget(self.settle_empty)
        layout.addWidget(settle_card)

        expense_card, expense_layout = collapsible_section("reports.expenses", "Expenses in period")
        self.expense_title = expense_card.title_label
        self.expense_table = QTableWidget()
        configure_table(
            self.expense_table,
            ["Date", "Description", "Amount", "Net", "Paid by", "Shared with", "Payment method"],
        )
        self.expense_table.setColumnHidden(3, True)
        expense_header = self.expense_table.horizontalHeader()
        expense_header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for column in (5, 6):
            expense_header.setSectionResizeMode(column, QHeaderView.ResizeMode.Interactive)
            expense_header.resizeSection(column, 170)
        expense_layout.addWidget(self.expense_table)
        expense_card.add_table(self.expense_table)
        self.expense_empty = empty_label("No expenses match this filter.")
        self.expense_empty.setVisible(False)
        expense_layout.addWidget(self.expense_empty)
        layout.addWidget(expense_card)
        layout.addStretch(1)

        self.bus.changed.connect(self.refresh)
        self.refresh()

    def refresh(self) -> None:
        self.filter.refresh_participants(self.service.participants.list_all())
        try:
            period = self.filter.period()
        except ValidationError as exc:
            show_message(self, "Invalid filter", str(exc))
            return
        participant_id = self.filter.participant_id()
        report = self.service.period_report(
            period, participant_id=participant_id, sort="date_desc"
        )

        savings = sum(e.amount_paise for e in report.expenses if e.credit_card_id is None)
        credit = report.total_paise - savings
        self.payment_summary.setText(f"Savings account  {format_inr(savings)}   ·   Credit cards  {format_inr(credit)}")
        methods = {}
        for expense in report.expenses:
            key = expense.credit_card_id
            count, total, name = methods.get(key, (0, 0, expense.payment_name))
            methods[key] = (count + 1, total + expense.amount_paise, name)
        clear_table(self.payment_table)
        self.payment_table.setRowCount(len(methods))
        for row, (card_id, (count, total, name)) in enumerate(methods.items()):
            self.payment_table.setItem(row, 0, make_item(("Credit card · " if card_id is not None else "") + name))
            self.payment_table.setItem(row, 1, make_item(str(count)))
            self.payment_table.setItem(row, 2, money_item(total))
        self.payment_table.setVisible(bool(methods))
        self.payment_empty.setVisible(not methods)
        self.total_value.setText(format_inr(report.total_paise))
        self.total_hint.setText(period.label)
        self.count_value.setText(str(report.expense_count))
        self.count_hint.setText(period.label)
        receivable = sum(r.closing_paise for r in report.rows if r.closing_paise > 0)
        payable = -sum(r.closing_paise for r in report.rows if r.closing_paise < 0)
        self.receive_value.setText(format_inr(receivable))
        self.pay_value.setText(format_inr(payable))
        self.expense_title.setText(f"Expenses in period · {period.label}")

        self.participant_table.setRowCount(len(report.rows))
        for row_index, row in enumerate(report.rows):
            name = row.name if row.active else f"{row.name} (inactive)"
            self.participant_table.setItem(row_index, 0, make_item(name))
            self.participant_table.setItem(row_index, 1, money_item(row.paid_paise))
            self.participant_table.setItem(row_index, 2, money_item(row.share_paise))
            self.participant_table.setItem(
                row_index, 3, money_item(row.net_period_paise, show_sign=True)
            )
            self.participant_table.setItem(
                row_index, 4, money_item(row.opening_paise, show_sign=True)
            )
            closing = money_item(row.closing_paise, show_sign=True)
            font = closing.font()
            font.setBold(True)
            closing.setFont(font)
            self.participant_table.setItem(row_index, 5, closing)
        self.participant_empty.setVisible(not report.rows)

        self.settle_table.setRowCount(len(report.suggestions))
        for row_index, transfer in enumerate(report.suggestions):
            self.settle_table.setItem(row_index, 0, make_item(transfer.from_name))
            self.settle_table.setItem(row_index, 1, make_item(transfer.to_name))
            self.settle_table.setItem(row_index, 2, money_item(transfer.amount_paise))
        self.settle_table.setVisible(bool(report.suggestions))
        self.settle_empty.setVisible(not report.suggestions)

        person = None
        if participant_id is not None:
            try:
                person = self.service.participants.get(participant_id).name
            except ValidationError:
                person = None
        self.expense_table.setColumnHidden(3, person is None)
        if person is not None:
            self.expense_table.setHorizontalHeaderItem(3, make_item(f"{person} net", align_right=True))
        self.expense_table.setRowCount(len(report.expenses))
        for row_index, expense in enumerate(report.expenses):
            net = expense.participant_net_paise(participant_id) if person is not None else None
            if net is not None:
                share = expense.participant_share_paise or 0
                self.expense_table.setItem(row_index, 3, participant_net_item(net, net + share, share, person))
            self.expense_table.setItem(
                row_index, 0, make_item(display_date(expense.expense_date))
            )
            self.expense_table.setItem(
                row_index,
                1,
                make_item(
                    expense.description,
                    tooltip=f"{expense.description} · {expense.split_type.title()} split\n{expense.notes}",
                ),
            )
            self.expense_table.setItem(
                row_index, 2, money_item(expense.amount_paise)
            )
            self.expense_table.setItem(row_index, 4, make_item(expense.payer_name))
            self.expense_table.setItem(
                row_index,
                5,
                make_item(expense.participant_names, tooltip=expense.participant_names),
            )
            self.expense_table.setItem(
                row_index,
                6,
                make_item(expense.payment_name, tooltip=expense.payment_name),
            )
        self.expense_table.setVisible(bool(report.expenses))
        self.expense_empty.setVisible(not report.expenses)
