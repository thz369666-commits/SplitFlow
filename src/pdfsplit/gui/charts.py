"""Matplotlib figures embedded in the comparison tab."""
from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("QT_API", "pyside6")

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
from PySide6.QtWidgets import QVBoxLayout, QWidget  # noqa: E402

from .locale_text import ALGORITHMS
from ..core.models import SplitResult  # noqa: E402

WITHIN_COLOR = "#2563EB"
OVER_COLOR = "#DC2626"
TIME_COLOR = "#0EA5E9"
TEXT_COLOR = "#334155"
GRID_COLOR = "#E2E8F0"

SHORT_LABELS = {
    "fixed": "Fixed-page",
    "average": "Average-size",
    "adaptive": "Split by size (measured)",
}


class ComparisonChart(QWidget):
    """Two small bar charts: output files (split by limit compliance) and runtime."""

    def __init__(self, parent: QWidget | None = None, *, chinese: bool = True) -> None:
        super().__init__(parent)
        self.chinese = chinese
        self.figure = Figure(figsize=(7.6, 3.05), dpi=110, facecolor="white")
        self.canvas = FigureCanvas(self.figure)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)
        self._results: list[SplitResult] = []
        self._draw_empty()

    # -- public API --------------------------------------------------------
    def update_results(self, results: list[SplitResult]) -> None:
        self._results = [r for r in results if r.status.value != "error"]
        if not self._results:
            self._draw_empty()
            return
        self._draw()

    def save_png(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self.figure.savefig(target, dpi=200, bbox_inches="tight", facecolor="white")
        return target

    # -- drawing -----------------------------------------------------------
    def _prepare(self) -> tuple:
        self.figure.clear()
        axes = self.figure.subplots(1, 2, gridspec_kw={"width_ratios": [1.05, 1.0]})
        self.figure.subplots_adjust(left=0.07, right=0.985, top=0.86, bottom=0.21, wspace=0.28)
        return axes

    def _style(self, ax, title: str, ylabel: str) -> None:
        ax.set_title(title, fontsize=10, color=TEXT_COLOR, fontweight="bold", loc="left", pad=8)
        ax.set_ylabel(ylabel, fontsize=8.5, color=TEXT_COLOR)
        ax.tick_params(axis="both", labelsize=8.5, colors=TEXT_COLOR, length=0)
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_color(GRID_COLOR)
        ax.spines["bottom"].set_color(GRID_COLOR)
        ax.yaxis.grid(True, color=GRID_COLOR, linewidth=0.8)
        ax.set_axisbelow(True)

    def _render(self) -> None:
        if self.chinese:
            from matplotlib.text import Text
            from matplotlib import font_manager
            # Use a local CJK typeface for both the canvas and exported PNG.
            families = ("Microsoft YaHei", "Microsoft JhengHei", "Noto Sans CJK SC",
                        "Source Han Sans SC", "SimHei", "SimSun", "PingFang SC")
            installed = {font.name for font in font_manager.fontManager.ttflist}
            family = next((name for name in families if name in installed), None)
            if family:
                for item in self.figure.findobj(Text):
                    item.set_fontfamily(family)
        self.canvas.draw_idle()

    def _draw_empty(self) -> None:
        self.figure.clear()
        ax = self.figure.add_subplot(111)
        ax.set_axis_off()
        ax.text(
            0.5,
            0.56,
            "暂无对比结果" if self.chinese else "No comparison yet",
            ha="center",
            va="center",
            fontsize=12,
            color="#475569",
            fontweight="bold",
            transform=ax.transAxes,
        )
        ax.text(
            0.5,
            0.40,
            "选择 PDF，设置评估上限后点击“开始对比”。" if self.chinese else
            "Choose a PDF, set a size limit and click Run comparison.",
            ha="center",
            va="center",
            fontsize=9,
            color="#94A3B8",
            transform=ax.transAxes,
        )
        self._render()

    def _draw(self) -> None:
        files_ax, time_ax = self._prepare()
        names = dict(ALGORITHMS) if self.chinese else dict(SHORT_LABELS)
        names["adaptive"] = "按大小拆分\n（逐页实测）" if self.chinese else "Split by size\n(measured)"
        labels = [names.get(r.strategy, r.strategy) for r in self._results]
        x = range(len(self._results))

        within = [r.output_count - r.oversize_count for r in self._results]
        over = [r.oversize_count for r in self._results]

        files_ax.bar(x, within, width=0.52, color=WITHIN_COLOR, label="达标" if self.chinese else "Within limit", zorder=3)
        files_ax.bar(x, over, width=0.52, bottom=within, color=OVER_COLOR, label="超限" if self.chinese else "Over limit", zorder=3)
        files_ax.set_xticks(list(x), labels, fontsize=8.5)
        self._style(files_ax, "输出文件数" if self.chinese else "Output files", "文件数" if self.chinese else "Files")
        files_ax.legend(
            fontsize=7.5,
            frameon=False,
            loc="upper center",
            ncol=2,
            handlelength=1.0,
            borderaxespad=0.2,
            labelcolor=TEXT_COLOR,
        )
        top = max([w + o for w, o in zip(within, over)] + [1])
        files_ax.set_ylim(0, top * 1.45)
        for i, (w, o) in enumerate(zip(within, over)):
            total = w + o
            files_ax.text(i, total + top * 0.05, str(total), ha="center", va="bottom",
                          fontsize=9, color=TEXT_COLOR, fontweight="bold")

        times = [r.elapsed_seconds for r in self._results]
        time_ax.bar(x, times, width=0.52, color=TIME_COLOR, zorder=3)
        time_ax.set_xticks(list(x), labels, fontsize=8.5)
        self._style(time_ax, "耗时" if self.chinese else "Runtime", "秒" if self.chinese else "Seconds")
        peak = max(times + [0.01])
        time_ax.set_ylim(0, peak * 1.45)
        for i, value in enumerate(times):
            time_ax.text(i, value + peak * 0.08, f"{value:.2f} 秒" if self.chinese else f"{value:.2f}s", ha="center", va="bottom",
                         fontsize=8.5, color=TEXT_COLOR)

        self._render()
