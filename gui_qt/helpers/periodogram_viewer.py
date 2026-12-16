# -*- coding: utf-8 -*-
"""Viewer périodogramme Qt (pyqtgraph) — marqueurs cliquables."""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from gui_qt.theme import (
    accent_pen,
    muted_label_qss,
    style_plot_widget,
)


class PeriodogramViewer(QWidget):
    """Courbe puissance vs période + marqueurs verticaux (clic gauche ajoute)."""

    markers_changed = Signal(list)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.markers: list[float] = []
        self._period: Optional[np.ndarray] = None
        self._power: Optional[np.ndarray] = None
        self._title = "Périodogramme"
        self._vline_items: list[pg.InfiniteLine] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        bar = QHBoxLayout()
        btn_add = QPushButton("Ajouter marqueur…")
        btn_add.clicked.connect(self.add_marker)
        btn_clear = QPushButton("Vider marqueurs")
        btn_clear.clicked.connect(self.clear_markers)
        self.info = QLabel("")
        self.info.setStyleSheet(muted_label_qss())
        bar.addWidget(btn_add)
        bar.addWidget(btn_clear)
        bar.addWidget(self.info, stretch=1)
        root.addLayout(bar)

        self.plot = pg.PlotWidget()
        style_plot_widget(self.plot)
        self.plot.setLabel("bottom", "Période (jours)")
        self.plot.setLabel("left", "Puissance")
        self._curve = self.plot.plot([], [], pen=accent_pen(1.4))
        self.plot.scene().sigMouseClicked.connect(self._on_click)
        root.addWidget(self.plot, stretch=1)

    def plot_periodogram(
        self,
        period: Optional[Sequence[float]] = None,
        power: Optional[Sequence[float]] = None,
        title: str = "Périodogramme",
    ) -> None:
        if period is not None and power is not None:
            self._period = np.asarray(period, dtype=float)
            self._power = np.asarray(power, dtype=float)
        if self._period is None or self._power is None:
            return
        self._title = title
        self._curve.setData(self._period, self._power)
        self.plot.setTitle(title)
        self._redraw_markers()
        self.plot.enableAutoRange(axis="xy")

    def add_marker(self) -> None:
        val, ok = QInputDialog.getDouble(
            self, "Marqueur", "Période (jours) :", 1.0, 1e-6, 1e6, 6
        )
        if ok:
            self.markers.append(float(val))
            self._redraw_markers()
            self.markers_changed.emit(list(self.markers))

    def clear_markers(self) -> None:
        self.markers.clear()
        self._redraw_markers()
        self.markers_changed.emit([])

    def _on_click(self, event) -> None:
        if event.button() != 1:
            return
        pos = event.scenePos()
        if self.plot.plotItem.vb is None:
            return
        if not self.plot.plotItem.sceneBoundingRect().contains(pos):
            return
        mouse = self.plot.plotItem.vb.mapSceneToView(pos)
        p = float(mouse.x())
        if not np.isfinite(p) or p <= 0:
            return
        # Clic près d'un marqueur existant → suppression
        for m in list(self.markers):
            if abs(m - p) / max(m, 1e-9) < 0.02:
                self.markers.remove(m)
                self._redraw_markers()
                self.markers_changed.emit(list(self.markers))
                return
        self.markers.append(p)
        self._redraw_markers()
        self.markers_changed.emit(list(self.markers))

    def _redraw_markers(self) -> None:
        for item in self._vline_items:
            self.plot.removeItem(item)
        self._vline_items.clear()
        for m in self.markers:
            line = pg.InfiniteLine(
                pos=m,
                angle=90,
                pen=pg.mkPen("#C45C5C", width=1.5, style=Qt.PenStyle.DashLine),
                label=f"{m:.4f} j",
                labelOpts={"position": 0.92, "color": "#C45C5C"},
            )
            self.plot.addItem(line)
            self._vline_items.append(line)
        if self.markers:
            self.info.setText(
                "Marqueurs : " + ", ".join(f"{m:.4f} j" for m in sorted(self.markers))
            )
        else:
            self.info.setText("")
