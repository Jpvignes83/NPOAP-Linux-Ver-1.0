# -*- coding: utf-8 -*-
"""Viewer TTV / O–C Qt (pyqtgraph) — parité API utile avec ``gui.ttv_viewer``."""

from __future__ import annotations

from typing import Optional, Sequence

import numpy as np
import pyqtgraph as pg
from PySide6.QtWidgets import QVBoxLayout, QWidget

from gui_qt.theme import (
    BG,
    accent_pen,
    muted_brush,
    style_plot_widget,
    zero_line_pen,
)


class TTVViewer(QWidget):
    """Deux panneaux : O–C (haut) + résidus modèle (bas, optionnel)."""

    def __init__(self, parent: QWidget | None = None, title: str = "TTV / O–C") -> None:
        super().__init__(parent)
        self._title = title
        self.markers: list[float] = []

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)

        self.layout_widget = pg.GraphicsLayoutWidget()
        try:
            self.layout_widget.setBackground(BG)
        except Exception:
            pass
        self.plot_main = self.layout_widget.addPlot(row=0, col=0)
        self.plot_res = self.layout_widget.addPlot(row=1, col=0)
        style_plot_widget(self.plot_main)
        style_plot_widget(self.plot_res)
        self.plot_main.setLabel("left", "O − C (min)")
        self.plot_main.setLabel("bottom", "")
        self.plot_res.setLabel("left", "Résidus")
        self.plot_res.setLabel("bottom", "Cycle")
        self.plot_res.setXLink(self.plot_main)
        self.plot_main.showAxis("bottom", show=False)
        self.plot_main.addLegend(offset=(8, 8))
        self.layout_widget.ci.layout.setRowStretchFactor(0, 3)
        self.layout_widget.ci.layout.setRowStretchFactor(1, 1)
        root.addWidget(self.layout_widget, stretch=1)

        self._scatter = self.plot_main.plot(
            [],
            [],
            pen=None,
            symbol="o",
            symbolSize=7,
            symbolBrush=muted_brush(200),
            symbolPen=None,
            name="O − C",
        )
        self._err = pg.ErrorBarItem(
            x=np.array([]),
            y=np.array([]),
            height=np.array([]),
            beam=0.0,
            pen=accent_pen(1.0),
        )
        # ignoreBounds : les σ placeholders (ex. 0.08 j) ne doivent pas imposer ±150 min.
        self.plot_main.addItem(self._err, ignoreBounds=True)
        self._model = self.plot_main.plot([], [], pen=accent_pen(1.8), name="Modèle")
        self._zero = pg.InfiniteLine(pos=0.0, angle=0, pen=zero_line_pen(1.2))
        self.plot_main.addItem(self._zero)
        self._res_scatter = self.plot_res.plot(
            [],
            [],
            pen=None,
            symbol="o",
            symbolSize=5,
            symbolBrush=muted_brush(160),
            symbolPen=None,
        )
        self._res_zero = pg.InfiniteLine(pos=0.0, angle=0, pen=zero_line_pen(1.0))
        self.plot_res.addItem(self._res_zero)
        self.plot_main.setTitle(self._title)

    def clear_plot(self) -> None:
        self._scatter.setData([], [])
        self._model.setData([], [])
        self._res_scatter.setData([], [])
        self._err.setData(x=np.array([]), y=np.array([]), height=np.array([]))
        self.plot_main.setTitle(f"{self._title} (vide)")

    def plot_external_data(
        self,
        epoch_data: Sequence[float],
        oc_data: Sequence[float],
        yerr_data: Optional[Sequence[float]] = None,
        model_x: Optional[Sequence[float]] = None,
        model_y: Optional[Sequence[float]] = None,
        *,
        title: Optional[str] = None,
        oc_in_minutes: bool = True,
    ) -> None:
        """Trace O–C. Si ``oc_in_minutes`` est False, convertit jours → minutes."""
        epochs = np.asarray(epoch_data, dtype=float)
        oc = np.asarray(oc_data, dtype=float)
        if not oc_in_minutes:
            oc = oc * 24.0 * 60.0
        yerr = None
        if yerr_data is not None and len(yerr_data) == len(oc):
            yerr = np.asarray(yerr_data, dtype=float)
            if not oc_in_minutes:
                yerr = yerr * 24.0 * 60.0

        self._scatter.setData(epochs, oc)
        if yerr is not None and np.any(np.isfinite(yerr)):
            self._err.setData(x=epochs, y=oc, height=2.0 * np.abs(yerr))
        else:
            self._err.setData(x=np.array([]), y=np.array([]), height=np.array([]))

        model_y_plot: np.ndarray | None = None
        if model_x is not None and model_y is not None and len(model_x) > 0:
            mx = np.asarray(model_x, dtype=float)
            my = np.asarray(model_y, dtype=float)
            if not oc_in_minutes:
                my = my * 24.0 * 60.0
            model_y_plot = my
            self._model.setData(mx, my)
            # Résidus = data − modèle interpolé naïf aux mêmes époques si possible
            if len(mx) == len(epochs) and np.allclose(mx, epochs):
                self._res_scatter.setData(epochs, oc - my)
            else:
                self._res_scatter.setData([], [])
        else:
            self._model.setData([], [])
            self._res_scatter.setData([], [])

        self.plot_main.setTitle(title or self._title)
        self._apply_data_ranges(epochs, oc, yerr=yerr, model_y=model_y_plot)

    @staticmethod
    def _finite_minmax(arr: np.ndarray) -> tuple[float, float] | None:
        fin = arr[np.isfinite(arr)]
        if fin.size == 0:
            return None
        return float(np.min(fin)), float(np.max(fin))

    def _apply_data_ranges(
        self,
        epochs: np.ndarray,
        oc: np.ndarray,
        *,
        yerr: np.ndarray | None = None,
        model_y: Sequence[float] | np.ndarray | None = None,
    ) -> None:
        """Échelles X/Y calées sur les O–C (et le modèle), pas sur les σ aberrants."""
        if epochs.size == 0 or oc.size == 0:
            return

        xr = self._finite_minmax(epochs)
        if xr is None:
            return
        x0, x1 = xr
        pad_x = max(0.5, 0.05 * (x1 - x0 + 1e-9))
        self.plot_main.setXRange(x0 - pad_x, x1 + pad_x, padding=0.0)

        y_parts = [oc]
        if model_y is not None and len(model_y) > 0:
            y_parts.append(np.asarray(model_y, dtype=float))
        stack = np.concatenate([np.asarray(p, dtype=float).ravel() for p in y_parts])
        yr = self._finite_minmax(stack)
        if yr is None:
            return
        y_lo, y_hi = yr

        # Inclure les barres d'erreur « typiques » seulement (médiane × 10, plancher 1 min).
        if yerr is not None and yerr.size == oc.size:
            ye = np.asarray(yerr, dtype=float)
            mask = np.isfinite(ye) & np.isfinite(oc) & (ye >= 0)
            if np.any(mask):
                med = float(np.median(ye[mask]))
                rms = float(np.sqrt(np.mean(stack[np.isfinite(stack)] ** 2)))
                cap = max(10.0 * med if med > 0 else 0.0, 5.0 * rms, 1.0)
                use = mask & (ye <= cap)
                if np.any(use):
                    y_lo = min(y_lo, float(np.min(oc[use] - ye[use])))
                    y_hi = max(y_hi, float(np.max(oc[use] + ye[use])))

        # O–C : garder zéro visible
        y_lo = min(y_lo, 0.0)
        y_hi = max(y_hi, 0.0)
        span = y_hi - y_lo
        margin = max(0.15 * span if span > 0 else 0.0, 0.1)
        if span < 1e-6:
            margin = max(margin, 0.5)
        self.plot_main.setYRange(y_lo - margin, y_hi + margin, padding=0.0)
        self.plot_main.disableAutoRange()

        # Résidus : même logique X liée ; Y sur les points résiduels s'il y en a
        res_data = self._res_scatter.getData()
        if res_data is not None and res_data[0] is not None and len(res_data[0]) > 0:
            ry = np.asarray(res_data[1], dtype=float)
            rr = self._finite_minmax(ry)
            if rr is not None:
                r_lo, r_hi = rr
                r_lo = min(r_lo, 0.0)
                r_hi = max(r_hi, 0.0)
                r_span = r_hi - r_lo
                r_m = max(0.15 * r_span if r_span > 0 else 0.0, 0.05)
                if r_span < 1e-6:
                    r_m = max(r_m, 0.2)
                self.plot_res.setYRange(r_lo - r_m, r_hi + r_m, padding=0.0)
                self.plot_res.disableAutoRange()
        else:
            self.plot_res.enableAutoRange(axis="y")
