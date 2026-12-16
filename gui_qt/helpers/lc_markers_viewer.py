# -*- coding: utf-8 -*-
"""Viewer LC + marqueurs de période Qt — parité allégée ``gui.lc_markers_viewer``."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Optional, Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from gui_qt.helpers.filedialog import get_existing_directory
from gui_qt.helpers.transit_fit_dialog import TransitFitDialog
from gui_qt.theme import (
    muted_brush,
    muted_label_qss,
    style_plot_widget,
)

PERIOD_COLORS = [
    (231, 76, 60),
    (39, 174, 96),
    (52, 152, 219),
    (155, 89, 182),
    (243, 156, 18),
    (26, 188, 156),
]

MAX_DISPLAY_POINTS = 80_000


def _downsample(time: np.ndarray, flux: np.ndarray, max_pts: int = MAX_DISPLAY_POINTS):
    n = len(time)
    if n <= max_pts:
        return time, flux
    idx = np.linspace(0, n - 1, max_pts, dtype=int)
    return time[idx], flux[idx]


def _transit_windows(time: np.ndarray, period: float, t0: float) -> list[tuple[int, float]]:
    t_min, t_max = float(time.min()), float(time.max())
    if period <= 0:
        return []
    e0 = int(np.floor((t_min - t0) / period))
    e1 = int(np.ceil((t_max - t0) / period)) + 1
    return [
        (ep, t0 + ep * period)
        for ep in range(e0, e1 + 1)
        if t_min <= t0 + ep * period <= t_max
    ]


class LCMarkersViewer(QDialog):
    """Courbe de lumière + lignes de transit par période ; export mid-times CSV."""

    def __init__(
        self,
        parent,
        time,
        flux,
        periods: Sequence[float],
        *,
        t0: Optional[float] = None,
        flux_err=None,
        duration: float = 0.1,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("LC Markers — périodes sur la courbe")
        self.resize(1000, 640)
        self._time = np.asarray(time, dtype=float)
        self._flux = np.asarray(flux, dtype=float)
        self._ferr = None
        if flux_err is not None:
            fe = np.asarray(flux_err, dtype=float)
            if len(fe) == len(self._time):
                self._ferr = fe
        self._periods = [float(p) for p in periods if float(p) > 0]
        self._t0 = float(t0) if t0 is not None else float(np.nanmedian(self._time))
        self._duration = float(duration)
        # period -> {epoch: tc}
        self._mid_times: dict[float, dict[int, float]] = {}
        for p in self._periods:
            self._mid_times[p] = {ep: tc for ep, tc in _transit_windows(self._time, p, self._t0)}

        root = QVBoxLayout(self)
        bar = QHBoxLayout()
        btn_fit = QPushButton("Affiner mid-time (trapèze)…")
        btn_fit.clicked.connect(self._open_transit_fit_dialog)
        btn_export = QPushButton("Exporter mid-times CSV…")
        btn_export.clicked.connect(self._export_midtimes)
        btn_close = QPushButton("Fermer")
        btn_close.clicked.connect(self.accept)
        bar.addWidget(btn_fit)
        bar.addWidget(btn_export)
        bar.addStretch(1)
        bar.addWidget(btn_close)
        root.addLayout(bar)

        self.info = QLabel("")
        self.info.setStyleSheet(muted_label_qss())
        self.info.setWordWrap(True)
        root.addWidget(self.info)

        self.plot = pg.PlotWidget()
        style_plot_widget(self.plot)
        self.plot.setLabel("bottom", "Time (BJD)")
        self.plot.setLabel("left", "Flux")
        root.addWidget(self.plot, stretch=1)
        self._vline_items: list[pg.InfiniteLine] = []
        self._redraw()

    def _redraw(self) -> None:
        self.plot.clear()
        t, f = _downsample(self._time, self._flux)
        self.plot.plot(
            t,
            f,
            pen=None,
            symbol="o",
            symbolSize=3,
            symbolBrush=muted_brush(160),
            symbolPen=None,
        )
        self._vline_items.clear()
        parts = []
        for i, p in enumerate(self._periods):
            color = PERIOD_COLORS[i % len(PERIOD_COLORS)]
            pen = pg.mkPen(color, width=1.4, style=Qt.PenStyle.DashLine)
            mids = self._mid_times.get(p) or {}
            for ep, tc in mids.items():
                line = pg.InfiniteLine(pos=tc, angle=90, pen=pen)
                self.plot.addItem(line)
                self._vline_items.append(line)
            parts.append(f"P={p:.5f} j ({len(mids)} transits)")
        self.info.setText(" · ".join(parts) if parts else "Aucune période.")
        self.plot.enableAutoRange(axis="xy")

    def _open_transit_fit_dialog(self) -> None:
        if not self._periods:
            QMessageBox.information(self, "Fit", "Aucune période fournie.")
            return
        p0 = self._periods[0]
        period_dict = {
            "period": p0,
            "duration": self._duration,
            "mid_times": dict(self._mid_times.get(p0) or {}),
        }

        def on_apply(ep, tc_new: float) -> None:
            self._mid_times.setdefault(p0, {})[int(ep)] = float(tc_new)
            self._redraw()

        dlg = TransitFitDialog(
            self, self._time, self._flux, self._ferr, period_dict, on_apply
        )
        dlg.exec()

    def _export_midtimes(self) -> None:
        out_dir = get_existing_directory(self, "Dossier d'export mid-times")
        if not out_dir:
            return
        base = Path(out_dir)
        n_files = 0
        for i, p in enumerate(self._periods):
            mids = self._mid_times.get(p) or {}
            if not mids:
                continue
            fp = base / f"midtimes_P{p:.6f}_color{i}.csv"
            with fp.open("w", encoding="utf-8", newline="") as fh:
                w = csv.writer(fh)
                w.writerow(["ok", "cycle", "transit_midtime", "transit_midtime_min", "transit_midtime_plus"])
                for ep, tc in sorted(mids.items()):
                    w.writerow([1, ep, f"{tc:.10f}", "0.001", "0.001"])
            n_files += 1
        QMessageBox.information(self, "Export", f"{n_files} fichier(s) écrit(s) dans {base}")
