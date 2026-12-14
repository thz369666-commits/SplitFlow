"""Continuous local PDF preview. Only visible pages are rasterized."""
from __future__ import annotations

from bisect import bisect_right
from collections import OrderedDict
from math import isfinite

from PySide6.QtCore import QObject, QRect, QRunnable, Qt, QThreadPool, Signal, Slot
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import (
    QAbstractScrollArea, QAbstractSpinBox, QFrame, QHBoxLayout, QLabel,
    QPushButton, QSpinBox, QVBoxLayout, QWidget,
)

# PDFium calls must be serialized, including when the UI is rebuilt in a new language.
_pool = QThreadPool()
_pool.setMaxThreadCount(1)


class _Ready(QObject):
    result = Signal(int, int, object)


class _Render(QRunnable):
    def __init__(self, data, generation, index, width, channel):
        super().__init__()
        self.data, self.generation = data, generation
        self.index, self.width, self.channel = index, width, channel

    def run(self):
        result = None
        try:
            import pypdfium2 as pdfium
            with pdfium.PdfDocument(self.data) as pdf:
                if self.index == -1:
                    result = [pdf.get_page_size(i) for i in range(len(pdf))]
                else:
                    page = pdf[self.index]
                    try:
                        w, h = page.get_size()
                        scale = min(self.width / w, 2700 / h)
                        bitmap = page.render(scale=scale)
                        try:
                            rgb = bitmap.to_pil().convert("RGB")
                            result = QImage(rgb.tobytes(), rgb.width, rgb.height,
                                            rgb.width * 3, QImage.Format.Format_RGB888).copy()
                        finally:
                            bitmap.close()
                    finally:
                        page.close()
        except Exception:
            # An unsupported page must not prevent extracting the original PDF data.
            result = None
        self.channel.result.emit(self.generation, self.index, result)


class PageView(QAbstractScrollArea):
    page_changed = Signal(int)

    def __init__(self, chinese):
        super().__init__()
        self.chinese = chinese
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.verticalScrollBar().setSingleStep(42)
        self.setAccessibleName("PDF 预览" if chinese else "PDF preview")
        self.channel = _Ready()
        self.channel.result.connect(self._received)
        self.generation = 0
        self.data = None
        self.pending = False
        self.cache = OrderedDict()
        self.sizes = []
        self.tops = []
        self.rects = []
        self.current = 1
        self.error = False
        self.count = 0
        self.verticalScrollBar().valueChanged.connect(self._scrolled)

    def load(self, document, page=1):
        self.generation += 1
        self.pending = False
        self.cache.clear()
        self.sizes, self.tops, self.rects = [], [], []
        self.error = False
        self.data = None
        self.current = page
        self.count = document.page_count if document else 0
        self.verticalScrollBar().setRange(0, 0)
        if document:
            # Use the same snapshot as pypdf, even if the file on disk has changed.
            self.data = document.reader.stream.getvalue()
            self._queue(-1)
        self.viewport().update()

    def _queue(self, index):
        if self.pending or self.data is None:
            return
        self.pending = True
        width = 0 if index < 0 else min(2000, self.rects[index].width() * 2)
        _pool.start(_Render(self.data, self.generation, index, width, self.channel))

    @Slot(int, int, object)
    def _received(self, generation, index, result):
        if generation != self.generation:
            return
        self.pending = False
        if index == -1:
            if (not result or len(result) != self.count
                    or any(not (isfinite(w) and isfinite(h) and w > 0 and h > 0) for w, h in result)):
                self.error = True
            else:
                self.sizes = result
                self._layout_pages()
        else:
            self.cache[index] = result
            while len(self.cache) > 8:
                self.cache.popitem(last=False)
        self.viewport().update()

    def _layout_pages(self):
        if not self.sizes:
            return
        view = self.viewport()
        current = self.current
        self.tops, self.rects = [], []
        y = 18
        for w, h in self.sizes:
            scale = min(max(view.width() - 48, 100) / w, 690 / w, 2050 / h)
            width, height = max(1, round(w * scale)), max(60, round(h * scale))
            self.tops.append(y)
            self.rects.append(QRect((view.width() - width) // 2, y, width, height))
            y += height + 18
        bar = self.verticalScrollBar()
        bar.setPageStep(view.height())
        bar.setRange(0, max(0, y - view.height(), self.tops[-1] - 18))
        self.jump(current)

    def jump(self, page):
        if not 1 <= page <= self.count:
            return
        self.current = page
        if self.tops:
            self.verticalScrollBar().setValue(self.tops[page - 1] - 18)
        self.page_changed.emit(page)
        self.viewport().update()

    def _scrolled(self, value):
        if self.tops:
            page = max(1, bisect_right(self.tops, value + min(72, self.viewport().height() // 4)))
            if page != self.current:
                self.current = page
                self.page_changed.emit(page)
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._layout_pages()

    def paintEvent(self, event):
        view = self.viewport()
        painter = QPainter(view)
        painter.fillRect(view.rect(), QColor("#E7ECF4"))
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setPen(QColor("#52657E"))
        loading = "正在加载页面…" if self.chinese else "Loading page…"
        fail = "无法预览，可继续按页码拆分" if self.chinese else "Preview unavailable. Splitting is still available."
        if not self.tops:
            label = ("选择 PDF 文件以预览" if self.chinese else "Choose a PDF to preview")
            if self.data is not None:
                label = fail if self.error else loading
            painter.drawText(view.rect(), Qt.AlignmentFlag.AlignCenter, label)
        else:
            offset = self.verticalScrollBar().value()
            start = max(0, bisect_right(self.tops, offset) - 1)
            for i in range(start, len(self.tops)):
                rect = self.rects[i].translated(0, -offset)
                if rect.top() >= view.height():
                    break
                if rect.bottom() < 0:
                    continue
                painter.fillRect(rect.adjusted(-1, 0, 1, 2), QColor("#D1DAE6"))
                painter.fillRect(rect, Qt.GlobalColor.white)
                if i not in self.cache:
                    self._queue(i)
                    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, loading)
                elif self.cache[i] is None:
                    painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, fail)
                else:
                    self.cache.move_to_end(i)
                    painter.drawImage(rect, self.cache[i])
        painter.end()


class Preview(QWidget):
    def __init__(self, chinese):
        super().__init__()
        self.document = None
        self.view = PageView(chinese)
        self.previous = QPushButton("上一页" if chinese else "Previous")
        self.next = QPushButton("下一页" if chinese else "Next")
        self.page = QSpinBox()
        self.page.setButtonSymbols(QAbstractSpinBox.ButtonSymbols.NoButtons)
        self.page.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.page.setFixedWidth(76)
        self.page.setAccessibleName("跳转到页码" if chinese else "Go to page")
        self.total = QLabel()
        self.previous.clicked.connect(lambda: self.view.jump(self.view.current - 1))
        self.next.clicked.connect(lambda: self.view.jump(self.view.current + 1))
        self.page.setKeyboardTracking(False)
        self.page.valueChanged.connect(self.view.jump)
        self.view.page_changed.connect(self._position)
        row = QHBoxLayout()
        row.addStretch()
        for widget in (self.previous, self.page, self.total, self.next):
            row.addWidget(widget)
        row.addStretch()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.view, 1)
        layout.addLayout(row)
        self.load(None)

    def _position(self, n):
        self.page.blockSignals(True)
        self.page.setValue(n)
        self.page.blockSignals(False)
        self.previous.setEnabled(n > 1)
        self.next.setEnabled(n < self.view.count)

    def load(self, document, page=1):
        self.document = document
        count = document.page_count if document else 0
        self.page.blockSignals(True)
        self.page.setRange(1 if count else 0, count)
        self.page.blockSignals(False)
        self.page.setEnabled(bool(count))
        self.total.setText(f"/  {count}")
        self.view.load(document, page)
        self._position(page if count else 0)

