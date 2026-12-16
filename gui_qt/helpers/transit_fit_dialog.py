# -*- coding: utf-8 -*-
"""Dialogue Qt d'affinage mid-time (fit trapèze) — parité ``gui.transit_fit_dialog``."""

from __future__ import annotations

from typing import Any, Callable, Optional

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from core.transit_fitter import fit_trapezoid_transit, model_flux, slice_window
from core.wotan_detrend import (
    default_window_length,
    flatten_segment_with_transit_mask,
    is_wotan_available,
)
from gui_qt.theme import accent_pen, muted_brush, muted_label_qss, style_plot_widget

WOTAN_METHOD_CHOICES = ("biweight", "median", "mean", "huber", "lowess")


class TransitFitDialog(QDialog):
    """Sélection d'époque → fenêtre locale → fit trapèze → appliquer Tc."""

    def __init__(
        self,
        parent,
        time_full,
        flux_full,
        flux_err_full,
        period_dict: dict[str, Any],
        on_apply: Callable[[Any, float], None],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Affiner le mid-time (fit trapèze)")
        self.resize(920, 700)
        self._on_apply = on_apply
        self._d = period_dict
        self._time = np.asarray(time_full, dtype=float)
        self._flux = np.asarray(flux_full, dtype=float)
        self._ferr: Optional[np.ndarray] = None
        if flux_err_full is not None:
            fe = np.asarray(flux_err_full, dtype=float)
            if len(fe) == len(self._time):
                self._ferr = fe
        self._last_fit: Optional[dict[str, Any]] = None
        self._wotan_ok = is_wotan_available()

        root = QVBoxLayout(self)
        form = QFormLayout()
        mid = period_dict.get("mid_times") or {}
        self._epoch_keys = sorted(mid.keys())
        self._combo = QComboBox()
        for ep in self._epoch_keys:
            tc = self._unpack_tc(mid[ep])
            self._combo.addItem(f"Époque {ep}  (Tc ≈ {tc:.6f})", ep)
        self._combo.currentIndexChanged.connect(self._refresh_plot_data_only)
        form.addRow("Époque :", self._combo)

        self._half_win = QDoubleSpinBox()
        self._half_win.setDecimals(6)
        self._half_win.setRange(1e-4, 10.0)
        P = float(period_dict.get("period") or 0.1)
        self._half_win.setValue(max(0.02, min(P * 0.08, 0.6)))
        form.addRow("Demi-fenêtre (j) :", self._half_win)

        dur = float(period_dict.get("duration") or max(0.02, P * 0.05))
        self._width = QDoubleSpinBox()
        self._width.setDecimals(6)
        self._width.setRange(1e-4, 5.0)
        self._width.setValue(dur)
        form.addRow("Largeur transit T14 (j) :", self._width)

        self._ingress = QDoubleSpinBox()
        self._ingress.setDecimals(3)
        self._ingress.setRange(0.01, 0.9)
        self._ingress.setValue(0.25)
        form.addRow("Ingress (fraction) :", self._ingress)

        self._fit_slope = QCheckBox("Ajuster pente baseline")
        self._fit_slope.setChecked(True)
        form.addRow(self._fit_slope)

        self._use_wotan = QCheckBox("Wotan avant fit (masque transit)")
        self._use_wotan.setEnabled(self._wotan_ok)
        form.addRow(self._use_wotan)
        self._wotan_method = QComboBox()
        self._wotan_method.addItems(list(WOTAN_METHOD_CHOICES))
        self._wotan_method.setEnabled(self._wotan_ok)
        form.addRow("Méthode Wotan :", self._wotan_method)
        root.addLayout(form)

        row = QHBoxLayout()
        btn_fit = QPushButton("Lancer le fit")
        btn_fit.clicked.connect(self._run_fit)
        btn_apply = QPushButton("Appliquer Tc à cette époque")
        btn_apply.clicked.connect(self._apply)
        row.addWidget(btn_fit)
        row.addWidget(btn_apply)
        row.addStretch(1)
        root.addLayout(row)

        self._status = QLabel("Choisissez une époque puis « Lancer le fit ».")
        self._status.setStyleSheet(muted_label_qss())
        root.addWidget(self._status)

        self.plot = pg.PlotWidget()
        style_plot_widget(self.plot)
        self.plot.setLabel("bottom", "Temps")
        self.plot.setLabel("left", "Flux")
        self._scatter = self.plot.plot(
            [], [], pen=None, symbol="o", symbolSize=4, symbolBrush=muted_brush(180)
        )
        self._model = self.plot.plot([], [], pen=accent_pen(1.8))
        self._tc_line = pg.InfiniteLine(pos=0.0, angle=90, pen=accent_pen(1.2))
        self.plot.addItem(self._tc_line)
        root.addWidget(self.plot, stretch=1)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        buttons.rejected.connect(self.reject)
        buttons.accepted.connect(self.accept)
        root.addWidget(buttons)

        self._refresh_plot_data_only()

    @staticmethod
    def _unpack_tc(raw: Any) -> float:
        if isinstance(raw, (tuple, list)):
            return float(raw[0])
        return float(raw)

    def _selected_epoch(self) -> tuple[Any, Optional[float]]:
        i = self._combo.currentIndex()
        if i < 0 or i >= len(self._epoch_keys):
            return None, None
        ep = self._epoch_keys[i]
        tc = self._unpack_tc((self._d.get("mid_times") or {}).get(ep))
        return ep, tc

    def _refresh_plot_data_only(self) -> None:
        ep, tc = self._selected_epoch()
        if tc is None:
            self._scatter.setData([], [])
            self._model.setData([], [])
            return
        hw = float(self._half_win.value())
        t, f, _e = slice_window(self._time, self._flux, self._ferr, tc, hw)
        self._scatter.setData(t, f)
        self._model.setData([], [])
        self._tc_line.setPos(tc)
        self.plot.setTitle(f"Fenêtre locale — époque {ep}")
        self.plot.enableAutoRange(axis="xy")
        self._last_fit = None

    def _run_fit(self) -> None:
        ep, tc = self._selected_epoch()
        if tc is None:
            self._status.setText("Aucune époque valide.")
            return
        hw = float(self._half_win.value())
        width = float(self._width.value())
        ing = float(self._ingress.value())
        t, f, e = slice_window(self._time, self._flux, self._ferr, tc, hw)
        if len(t) < 8:
            self._status.setText("Pas assez de points dans la fenêtre.")
            return

        f_fit = f
        e_fit = e
        note = ""
        if self._use_wotan.isChecked():
            if not self._wotan_ok:
                QMessageBox.critical(self, "Wotan", "Module wotan absent.")
                return
            method = self._wotan_method.currentText() or "biweight"
            try:
                f_fit, _trend, _mask, scale = flatten_segment_with_transit_mask(
                    t, f, tc, width, method=method, break_tolerance=0.0, edge_cutoff=0.0,
                    mask_edge_factor=1.15,
                )
            except Exception as exc:
                QMessageBox.critical(self, "Wotan", str(exc))
                return
            if e is not None:
                e_fit = e / max(scale, 1e-15)
            note = f" | Wotan ({method}, fen.≈{default_window_length(t):.4f} j)"

        out = fit_trapezoid_transit(
            t,
            f_fit,
            e_fit,
            t0_init=tc,
            half_window=hw,
            width_fixed=width,
            ingress_ratio=ing,
            fit_slope=self._fit_slope.isChecked(),
        )
        self._last_fit = out
        if not out.get("success"):
            self._status.setText(out.get("message", "Échec"))
            self._refresh_plot_data_only()
            return

        tc_new = float(out["t0"])
        self._scatter.setData(t, f_fit)
        try:
            t_model = np.linspace(float(t.min()), float(t.max()), 400)
            f_model = model_flux(t_model, out)
            self._model.setData(t_model, f_model)
        except Exception:
            self._model.setData([], [])
        self._tc_line.setPos(tc_new)
        self._status.setText(
            f"Époque {ep} : Tc = {tc_new:.8f} (± {out.get('t0_err', float('nan')):.2e}){note}"
        )
        self.plot.enableAutoRange(axis="xy")

    def _apply(self) -> None:
        ep, _tc = self._selected_epoch()
        if self._last_fit is None or not self._last_fit.get("success"):
            QMessageBox.information(self, "Appliquer", "Lancez d'abord un fit réussi.")
            return
        tc_new = float(self._last_fit["t0"])
        self._on_apply(ep, tc_new)
        self._status.setText(f"Tc appliqué à l'époque {ep} : {tc_new:.8f}")
        self.accept()
