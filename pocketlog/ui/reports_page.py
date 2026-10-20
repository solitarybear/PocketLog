from __future__ import annotations

from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QTableWidget,
    QVBoxLayout,
    QWidget,
)

from ..errors import ValidationError
from ..money import format_inr
from ..reports import ReportService
from .period_filter import PeriodFilterWidget
from .widgets import (
    DataBus,
    card_with_layout,
    clear_table,
    configure_table,
    display_date,
    empty_label,
    make_item,
    make_scroll_page,
    money_item,
    page_header,
    section_title,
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

        participants_card, participants_layout = card_with_layout()
        participants_layout.addWidget(section_title("Participant summary"))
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
        self.participant_empty = empty_label("No participants yet. Add people in Settings.")
        self.participant_empty.setVisible(False)
        participants_layout.addWidget(self.participant_empty)
        layout.addWidget(participants_card)

        settle_card, settle_layout = card_with_layout()
        settle_layout.addWidget(section_title("Settlement suggestions at period end"))
        settle_hint = QLabel(
            "Group-wide suggested transfers using all balances through the period end."
        )
        settle_hint.setObjectName("muted")
        settle_layout.addWidget(settle_hint)
        self.settle_table = QTableWidget()
        configure_table(self.settle_table, ["From", "To", "Amount"])
        settle_layout.addWidget(self.settle_table)
        self.settle_empty = empty_label("Everyone is settled up at this date.")
        self.settle_empty.setVisible(False)
        settle_layout.addWidget(self.settle_empty)
        layout.addWidget(settle_card)

        expense_card, expense_layout = card_with_layout()
        self.expense_title = section_title("Expenses in period")
        expense_layout.addWidget(self.expense_title)
        self.expense_table = QTableWidget()
        configure_table(
            self.expense_table,
            ["Date", "Description", "Amount", "Paid by", "Split", "Notes"],
        )
        self.expense_table.setMinimumHeight(230)
        expense_layout.addWidget(self.expense_table)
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
            QMessageBox.warning(self, "Invalid filter", str(exc))
            return
        participant_id = self.filter.participant_id()
        report = self.service.period_report(
            period, participant_id=participant_id, sort="date_desc"
        )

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

        self.expense_table.setRowCount(len(report.expenses))
        for row_index, expense in enumerate(report.expenses):
            self.expense_table.setItem(
                row_index, 0, make_item(display_date(expense.expense_date))
            )
            self.expense_table.setItem(
                row_index,
                1,
                make_item(
                    expense.description,
                    tooltip=expense.notes or expense.description,
                ),
            )
            self.expense_table.setItem(
                row_index, 2, money_item(expense.amount_paise)
            )
            self.expense_table.setItem(row_index, 3, make_item(expense.payer_name))
            self.expense_table.setItem(
                row_index,
                4,
                make_item("Equal" if expense.split_type == "equal" else "Custom"),
            )
            self.expense_table.setItem(
                row_index,
                5,
                make_item(expense.notes, tooltip=expense.notes or None),
            )
        self.expense_table.setVisible(bool(report.expenses))
        self.expense_empty.setVisible(not report.expenses)
