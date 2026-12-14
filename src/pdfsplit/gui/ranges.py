"""One independent, inclusive page interval per output PDF."""
from __future__ import annotations

from threading import Event

from PySide6.QtCore import Qt, Signal, QTimer, Slot
from PySide6.QtGui import QIntValidator
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget,
)

from ..core.models import format_bytes, format_count
from ..core.output import part_name
from .widgets import ElidedLabel
from .workers import MeasureRanges, SizeResults, size_pool


class PageField(QLineEdit):
    requested = Signal(int)

    def __init__(self, value, maximum):
        super().__init__(str(value) if value else "")
        self.setValidator(QIntValidator(1, maximum, self))
        self.setMaxLength(max(3, len(str(maximum))))
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.textEdited.connect(self._request)

    def _request(self):
        if self.hasAcceptableInput():
            self.requested.emit(int(self.text()))

    def focusInEvent(self, event):
        super().focusInEvent(event)
        if event.reason() in (Qt.FocusReason.MouseFocusReason, Qt.FocusReason.TabFocusReason,
                              Qt.FocusReason.BacktabFocusReason):
            self._request()
            QTimer.singleShot(0, self, self.selectAll)

    def number(self):
        return int(self.text()) if self.hasAcceptableInput() else 0


class RangeRow(QFrame):
    def __init__(self, start, end, maximum, chinese):
        super().__init__()
        self.setObjectName("RangeRow")
        self.chinese = chinese
        self.name = ElidedLabel("")
        self.name.setTextFormat(Qt.TextFormat.PlainText)
        self.name.setStyleSheet("font-weight:600;")
        self.count = QLabel()
        self.size_label = QLabel()
        self.size_label.setStyleSheet("font-size:12px;font-weight:600;color:#205BD6;")
        self.size_bytes = None
        self.remove = QPushButton("×")
        self.remove.setFixedSize(26, 25)
        self.remove.setStyleSheet("padding:0; border:0; background:transparent; font-size:18px; color:#64748B;")
        self.first = PageField(start, maximum)
        self.last = PageField(end, maximum)
        self.first.setPlaceholderText("起始" if chinese else "From")
        self.last.setPlaceholderText("结束" if chinese else "To")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(11, 7, 11, 10)
        layout.setSpacing(6)
        head = QHBoxLayout()
        head.addWidget(self.name, 1)
        head.addWidget(self.count)
        head.addSpacing(3)
        head.addWidget(self.size_label)
        head.addWidget(self.remove)
        layout.addLayout(head)
        fields = QHBoxLayout()
        fields.addWidget(QLabel("第" if chinese else "Pages"))
        fields.addWidget(self.first, 1)
        fields.addWidget(QLabel("到" if chinese else "to"))
        fields.addWidget(self.last, 1)
        if chinese:
            fields.addWidget(QLabel("页"))
        layout.addLayout(fields)

    def interval(self):
        return self.first.number(), self.last.number()

    def show_size(self, size=None, *, pending=False):
        self.size_bytes = size
        if size is not None:
            text = format_bytes(size)
            tip = f"{size:,} 字节" if self.chinese else f"{size:,} bytes"
        elif pending:
            text = "计算中…" if self.chinese else "Calculating…"
            tip = ""
        else:
            text = "—"
            tip = "大小暂不可用" if self.chinese else "Size unavailable"
        self.size_label.setText(text)
        self.size_label.setToolTip(tip)


class RangeEditor(QWidget):
    changed = Signal()
    requested = Signal(int)

    def __init__(self, chinese):
        super().__init__()
        self.chinese = chinese
        self.document = None
        self.rows = []
        self._sizes = {}
        self._cancel = Event()
        self._results = SizeResults()
        self._results.measured.connect(self._measured)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self._measure)
        self.setStyleSheet("QFrame#RangeRow {background:white;border-radius:9px;border:1px solid #D8E1EE;}")
        main = QVBoxLayout(self)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(7)
        self.summary = QLabel()
        self.summary.setStyleSheet("font-weight:600;")
        main.addWidget(self.summary)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea {background:transparent;}")
        contents = QWidget()
        contents.setObjectName("LeftBody")
        self.stack = QVBoxLayout(contents)
        self.stack.setContentsMargins(0, 0, 3, 0)
        self.stack.setSpacing(7)
        self.stack.setAlignment(Qt.AlignmentFlag.AlignTop)
        self.scroll.setWidget(contents)
        main.addWidget(self.scroll, 1)
        self.add_button = QPushButton("＋  增加拆分文件" if chinese else "+  Add output file")
        self.add_button.setStyleSheet("color:#205BD6; border:1px dashed #6C9AEB; background:#F0F6FF;")
        self.add_button.clicked.connect(self.append)
        main.addWidget(self.add_button)
        self.tip = QLabel()
        self.tip.setWordWrap(True)
        main.addWidget(self.tip)
        self.reset(None)

    def reset(self, document, ranges=None):
        self._sizes.clear()
        for row in self.rows:
            self.stack.removeWidget(row)
            row.hide()
            row.deleteLater()
        self.rows.clear()
        self.document = document
        self.add_button.setEnabled(document is not None)
        if document:
            for a, b in ranges or [(1, document.page_count)]:
                self._insert(a, b)
        self._refresh()

    def _insert(self, start, end):
        row = RangeRow(start, end, self.document.page_count, self.chinese)
        self.rows.append(row)
        self.stack.addWidget(row)
        for field in (row.first, row.last):
            field.textChanged.connect(self._refresh)
            field.requested.connect(self.requested)
        row.remove.clicked.connect(lambda: self._remove(row))
        return row

    def append(self):
        if not self.document:
            return
        last = self.rows[-1].last.number()
        more = 0 < last < self.document.page_count
        row = self._insert(last + 1 if more else 0, self.document.page_count if more else 0)
        self._refresh()
        row.first.setFocus()
        row.first.selectAll()
        QTimer.singleShot(0, row, lambda: self.scroll.ensureWidgetVisible(row, 0, 5))
        if more:
            self.requested.emit(last + 1)

    def _remove(self, row):
        if len(self.rows) <= 1:
            return
        self.rows.remove(row)
        self.stack.removeWidget(row)
        row.hide()
        row.deleteLater()
        self._refresh()

    def values(self):
        return tuple(row.interval() for row in self.rows)

    def valid(self):
        return bool(self.rows) and all(1 <= a <= b <= self.document.page_count for a, b in self.values())

    def stop_measuring(self):
        self._timer.stop()
        self._cancel.set()

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh_sizes()

    def hideEvent(self, event):
        self.stop_measuring()
        super().hideEvent(event)

    def refresh_sizes(self, parts=()):
        self.stop_measuring()
        for part in parts:
            self._sizes[part.first_page, part.last_page] = part.size_bytes
        for row in self.rows:
            a, b = key = row.interval()
            pending = 1 <= a <= b and key not in self._sizes
            row.show_size(self._sizes.get(key), pending=pending)
            if pending and self.isVisible() and self.isEnabled():
                self._timer.start()

    def _measure(self):
        keys = dict.fromkeys((a, b) for a, b in self.values()
                             if 1 <= a <= b and (a, b) not in self._sizes)
        if keys:
            self._cancel = Event()
            size_pool.start(MeasureRanges(self.document, tuple(keys), self._cancel, self._results))

    @Slot(object, object, object)
    def _measured(self, token, key, size):
        if token.is_set() or token is not self._cancel:
            return
        self._sizes[key] = size
        for row in self.rows:
            if row.interval() == key:
                row.show_size(size)

    def _refresh(self):
        total = 0
        en = not self.chinese
        message = ""
        for i, row in enumerate(self.rows, 1):
            name = part_name(self.document.path.stem, i)
            row.name.setText(name)
            row.remove.setVisible(len(self.rows) > 1)
            row.remove.setAccessibleName(("Remove " if en else "移除 ") + name)
            row.first.setAccessibleName(name + (" start page" if en else " 起始页"))
            row.last.setAccessibleName(name + (" end page" if en else " 结束页"))
            a, b = row.interval()
            if not a or not b or a > b:
                row.count.setText("—")
                if not message:
                    if a and b:
                        message = ("Start page must not exceed end page." if en else "起始页不能大于结束页。")
                    else:
                        n = self.document.page_count
                        message = f"Enter pages between 1 and {n}." if en else f"请填写 1 至 {n} 之间的页码。"
            else:
                total += b - a + 1
                row.count.setText(format_count(b-a+1, "page") if en else f"{b-a+1} 页")
            row.count.setStyleSheet("font-size:12px;color:#52657E;")
        count = len(self.rows)
        self.summary.setText(f"{format_count(count, 'file')}  ·  {format_count(total, 'page')}"
                             if en else f"拆分文件  ·  {count} 份，共 {total} 页")
        self.tip.setStyleSheet("font-size:12px; color:" + ("#B45309" if message else "#63758D") + ";")
        self.tip.setText(message or ("Page ranges may overlap." if en else "不同文件可以重复选择同一页。"))
        self.refresh_sizes()
        self.changed.emit()

