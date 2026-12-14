"""Small reusable widgets used by the main window."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter, QPaintEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme


class Card(QFrame):
    """White rounded container with an optional title row."""

    def __init__(self, title: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(16, 14, 16, 16)
        self._layout.setSpacing(10)
        if title:
            label = QLabel(title.upper())
            label.setObjectName("CardTitle")
            self._layout.addWidget(label)

    def body(self) -> QVBoxLayout:
        return self._layout

    def add(self, widget: QWidget, stretch: int = 0) -> None:
        self._layout.addWidget(widget, stretch)


class StatCard(QFrame):
    """Headline number used on the results page."""

    def __init__(self, caption: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")
        self.setMinimumHeight(74)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 10)
        layout.setSpacing(2)

        self._caption = QLabel(caption.upper())
        self._caption.setStyleSheet(
            f"font-size: 10px; font-weight: 700; color: {theme.TEXT_MUTED}; letter-spacing: 0.4px;"
        )
        self._value = QLabel("--")
        self._value.setStyleSheet(f"font-size: 20px; font-weight: 600; color: {theme.TEXT};")
        self._hint = QLabel("")
        self._hint.setStyleSheet(f"font-size: 11px; color: {theme.TEXT_MUTED};")

        layout.addWidget(self._caption)
        layout.addWidget(self._value)
        layout.addWidget(self._hint)
        layout.addStretch(1)

    def set_value(self, value: str, hint: str = "", color: str | None = None) -> None:
        self._value.setText(value)
        self._value.setStyleSheet(
            f"font-size: 20px; font-weight: 600; color: {color or theme.TEXT};"
        )
        self._hint.setText(hint)


class ElidedLabel(QLabel):
    """A label that shortens long file paths instead of widening the window."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._full_text = text
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.setToolTip(text)
        super().setText(text)

    def setText(self, text: str) -> None:  # noqa: N802 - Qt naming
        self._full_text = text
        self.setToolTip(text)
        self._apply()

    def full_text(self) -> str:
        return self._full_text

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._apply()

    def _apply(self) -> None:
        metrics = QFontMetrics(self.font())
        width = max(self.width() - 2, 40)
        super().setText(metrics.elidedText(self._full_text, Qt.TextElideMode.ElideMiddle, width))


class Chip(QLabel):
    """Small pill used for file facts (size, page count)."""

    def __init__(self, text: str = "", parent: QWidget | None = None) -> None:
        super().__init__(text, parent)
        self.set_style("neutral")

    def set_style(self, kind: str) -> None:
        colors = {
            "neutral": (theme.BG, theme.TEXT_MUTED, theme.BORDER),
            "accent": (theme.ACCENT_SOFT, theme.ACCENT, "#C7DBFF"),
            "ok": (theme.SUCCESS_SOFT, theme.SUCCESS, "#BBF7D0"),
            "warn": (theme.WARNING_SOFT, theme.WARNING, "#FDE68A"),
            "danger": (theme.DANGER_SOFT, theme.DANGER, "#FECACA"),
        }[kind]
        self.setStyleSheet(
            f"background: {colors[0]}; color: {colors[1]}; border: 1px solid {colors[2]};"
            "border-radius: 10px; padding: 2px 9px; font-size: 11px; font-weight: 600;"
        )


class Banner(QFrame):
    """A one-line status strip under the results table."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("Banner")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(10)
        self._icon = QLabel("i")
        self._icon.setFixedWidth(16)
        self._icon.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._text = QLabel("")
        self._text.setWordWrap(True)
        layout.addWidget(self._icon, 0, Qt.AlignmentFlag.AlignTop)
        layout.addWidget(self._text, 1)
        self.show_message("", "neutral")

    def show_message(self, message: str, kind: str = "neutral") -> None:
        palette = {
            "neutral": (theme.BG, theme.TEXT_MUTED, theme.BORDER),
            "ok": (theme.SUCCESS_SOFT, theme.SUCCESS, "#BBF7D0"),
            "warn": (theme.WARNING_SOFT, theme.WARNING, "#FDE68A"),
            "danger": (theme.DANGER_SOFT, theme.DANGER, "#FECACA"),
        }[kind]
        self.setStyleSheet(
            f"QFrame#Banner {{ background: {palette[0]}; border: 1px solid {palette[2]};"
            f"border-radius: 8px; }}"
        )
        self._text.setStyleSheet(f"color: {palette[1]}; font-size: 12px;")
        self._text.setText(message)
        self._icon.setStyleSheet(f"color: {palette[1]}; font-weight: 700;")
        self._icon.setText({"neutral": "i", "ok": "✓", "warn": "!", "danger": "×"}[kind])


class Separator(QFrame):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedHeight(1)
        self.setStyleSheet(f"background: {theme.BORDER};")


def titled_row(title: str, value_widget: QWidget) -> QWidget:
    """`label` on the left, control on the right."""
    wrapper = QWidget()
    layout = QHBoxLayout(wrapper)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(8)
    label = QLabel(title)
    label.setObjectName("FieldLabel")
    label.setMinimumWidth(96)
    layout.addWidget(label, 0)
    layout.addWidget(value_widget, 1)
    return wrapper
