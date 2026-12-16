# -*- coding: utf-8 -*-
"""Photométrie exoplanètes — shell HOPS (panneau Qt) + ExoPlanetPie A–H.

HOPS : intégration Qt via ``gui_qt.hops_panel.HopsPanel`` (QProcess dédié,
journal, statut) — pas d'embed Tk dans le process NPOAP-Qt.
"""

from __future__ import annotations

import csv
import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

import config
from core.exoplanetpie_pipeline import (
    SUPPORTED_FILTERS,
    PlanetParams,
    TransitFitResult,
    TTVFitResult,
    _batman_lightcurve,
    detrend_and_normalize,
    diagnostics,
    download_satellite_lightcurve,
    fetch_planet_from_exoclock,
    fetch_planet_from_nasa_archive,
    fit_transit_batman_ultranest,
    fit_ttv,
    list_satellite_lightcurves,
    load_midtimes,
    load_ttv_result,
    merge_midtimes,
    save_midtimes,
    save_transit_segment,
    save_ttv_result,
    slice_transits,
)
from gui_qt.helpers.filedialog import (
    get_existing_directory,
    get_open_file_name,
    get_open_file_names,
    get_save_file_name,
)
from gui_qt.helpers.lc_markers_viewer import LCMarkersViewer
from gui_qt.helpers.periodogram_viewer import PeriodogramViewer
from gui_qt.helpers.transit_fit_viewer import TransitFitViewer
from gui_qt.helpers.ttv_viewer import TTVViewer
from gui_qt.helpers.worker import run_in_thread
from gui_qt.hops_panel import HopsPanel
from gui_qt.manual_help import (
    add_manual_help_header,
    open_exoplanetpie_quickstart,
    open_user_manual_chapter,
)
from gui_qt.theme import muted_label_qss

logger = logging.getLogger(__name__)

_PLANET_FIELDS: list[tuple[str, str]] = [
    ("name", "Nom"),
    ("ra_deg", "RA [deg]"),
    ("dec_deg", "DEC [deg]"),
    ("teff", "Teff [K]"),
    ("logg", "log g [cgs]"),
    ("feh", "[Fe/H]"),
    ("rstar_rsun", "R* [Rsun]"),
    ("mstar_msun", "M* [Msun]"),
    ("period_d", "P [j]"),
    ("t0_bjd", "T0 [BJD_TDB]"),
    ("rp_over_rs", "Rp/Rs"),
    ("sma_over_rs", "a/Rs"),
    ("inclination_deg", "inc [deg]"),
    ("eccentricity", "ecc"),
    ("arg_periastron_deg", "ω [deg]"),
    ("duration_d", "Durée transit [j]"),
    ("source", "Source"),
]


def default_work_root() -> Path:
    base = Path(config.OUTPUT_DIR) / "exoplanetpie"
    base.mkdir(parents=True, exist_ok=True)
    return base


def work_subdir(name: str) -> Path:
    p = default_work_root() / name
    p.mkdir(parents=True, exist_ok=True)
    return p


def read_lightcurve_csv(path: Path) -> dict[str, np.ndarray]:
    """Lit un CSV/TXT ``time, flux[, flux_err]`` (miroir Tk)."""
    path = Path(path)
    raw = path.read_text(encoding="utf-8", errors="replace").splitlines()
    rows: list[list[float]] = []
    for ln in raw:
        s = ln.strip()
        if not s or s.startswith("#"):
            continue
        if "," in s:
            parts = [p.strip() for p in s.split(",")]
        elif "\t" in s:
            parts = [p.strip() for p in s.split("\t")]
        else:
            parts = s.split()
        try:
            vals = [float(p) for p in parts[:3] if p]
        except ValueError:
            continue
        if len(vals) >= 2:
            if len(vals) == 2:
                vals.append(float("nan"))
            rows.append(vals[:3])
    if not rows:
        raise ValueError(f"Aucune donnée numérique trouvée dans {path}.")
    arr = np.asarray(rows, dtype=float)
    return {"time": arr[:, 0], "flux": arr[:, 1], "flux_err": arr[:, 2]}


def _open_folder(path: Path) -> None:
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.startfile(str(path))  # type: ignore[attr-defined]
    except AttributeError:
        subprocess.Popen(["xdg-open", str(path)])


class _FitProgressBridge(QObject):
    """Pont thread-safe pour progression + résultats partiels du fit E."""

    progress = Signal(int, int, str)
    cycle_done = Signal(object)


class ExoplanetPieWorkflowTab(QWidget):
    """Panneau droit : workflow ExoPlanetPie natif A–H."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.planet = PlanetParams()
        self.raw_lc: dict[str, np.ndarray] | None = None
        self.raw_lc_path: Path | None = None
        self.segments: list[dict[str, Any]] = []
        self.segment_paths: list[Path] = []
        self.fit_results: list[TransitFitResult] = []
        self._sat_rows: list[dict[str, Any]] = []
        self._workers: list[Any] = []
        self._merger_data: dict[str, list[dict[str, Any]]] = {"a": [], "b": [], "m": []}
        self.merger_rows: list[dict[str, Any]] = []
        self._g_rows: list[dict[str, Any]] = []
        self.last_ttv_result: TTVFitResult | None = None
        self._fit_bridge = _FitProgressBridge(self)

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)

        help_bar = QHBoxLayout()
        caption = QLabel("Workflow ExoPlanetPie natif — batman + ultranest + ExoTETHyS")
        caption.setStyleSheet(muted_label_qss() + "font-style: italic;")
        help_bar.addWidget(caption, stretch=1)
        btn_man = QPushButton("Manuel §4.8…")
        btn_man.clicked.connect(
            lambda: open_user_manual_chapter(
                "48-workflow-exoplanetpie-natif", self.window()
            )
        )
        btn_qs = QPushButton("Mode d'emploi rapide")
        btn_qs.clicked.connect(lambda: open_exoplanetpie_quickstart(self.window()))
        help_bar.addWidget(btn_man)
        help_bar.addWidget(btn_qs)
        root.addLayout(help_bar)

        self.notebook = QTabWidget(self)
        root.addWidget(self.notebook, stretch=1)

        # Ordre UI : A Satellite → B NASA/AAVSO → C Get Planet → D/E…
        # (widgets internes tab_a=Get Planet, tab_b=Satellite, tab_c=NASA inchangés)
        self.tab_a = QWidget()
        self.tab_b = QWidget()
        self.tab_c = QWidget()
        self.tab_d = QWidget()
        self.tab_e = QWidget()
        self.tab_f = QWidget()
        self.tab_g = QWidget()
        self.tab_h = QWidget()
        self.notebook.addTab(self.tab_b, "A. Satellite Data")
        self.notebook.addTab(self.tab_c, "B. NASA / AAVSO")
        self.notebook.addTab(self.tab_a, "C. Get Planet")
        self.notebook.addTab(self.tab_d, "D. Prepare Data")
        self.notebook.addTab(self.tab_e, "E. Transit Fitter")
        self.notebook.addTab(self.tab_f, "F. Transit Merger")
        self.notebook.addTab(self.tab_g, "G. TTV")
        self.notebook.addTab(self.tab_h, "H. Visualizer")

        self._build_tab_a()
        self._build_tab_b()
        self._build_tab_c()
        self._build_tab_e()  # avant D : le viewer E reçoit les aperçus / cycles
        self._build_tab_d()
        self._build_tab_f()
        self._build_tab_g()
        self._build_tab_h()

        self._fit_bridge.progress.connect(self._e_on_fit_progress)
        self._fit_bridge.cycle_done.connect(self._e_on_cycle_done)

        diag = diagnostics()
        self.status = QLabel(self._status_text(diag))
        self.status.setStyleSheet(muted_label_qss())
        self.status.setWordWrap(True)
        root.addWidget(self.status)

    def _status_text(self, diag: dict[str, bool]) -> str:
        parts = [f"{name}: {'OK' if ok else '—'}" for name, ok in diag.items()]
        return "Dépendances — " + "   ".join(parts) + f"   |  Workdir : {default_work_root()}"

    def _set_busy(self, text: str) -> None:
        self.status.setText(text)

    def _keep_worker(self, pair: tuple[Any, Any]) -> None:
        self._workers.append(pair)

        def _drop(*_a: Any) -> None:
            try:
                self._workers.remove(pair)
            except ValueError:
                pass

        pair[0].finished.connect(_drop)

    # ── C. Get Planet (widget tab_a ; 3ᵉ onglet UI) ────────────────────────
    def _build_tab_a(self) -> None:
        layout = QVBoxLayout(self.tab_a)
        top = QGroupBox("1. Récupérer les éphémérides")
        top_l = QHBoxLayout(top)
        top_l.addWidget(QLabel("Nom planète :"))
        self.a_name = QLineEdit("WASP-12 b")
        self.a_name.setMinimumWidth(160)
        top_l.addWidget(self.a_name)
        for label, src in (
            ("from ExoClock", "exoclock"),
            ("from NASA Archive", "nasa"),
        ):
            btn = QPushButton(label)
            btn.clicked.connect(lambda _=False, s=src: self._a_fetch(s))
            top_l.addWidget(btn)
        btn_load = QPushButton("Charger fichier…")
        btn_load.clicked.connect(self._a_load_file)
        btn_save = QPushButton("Enregistrer…")
        btn_save.clicked.connect(self._a_save_file)
        top_l.addWidget(btn_load)
        top_l.addWidget(btn_save)
        top_l.addStretch(1)
        layout.addWidget(top)

        body = QGroupBox("2. Paramètres système (modifiables)")
        grid = QGridLayout(body)
        self.a_entries: dict[str, QLineEdit] = {}
        for i, (key, label) in enumerate(_PLANET_FIELDS):
            r, c = divmod(i, 2)
            grid.addWidget(QLabel(label + " :"), r, c * 2, alignment=Qt.AlignmentFlag.AlignRight)
            edit = QLineEdit(str(getattr(self.planet, key)))
            self.a_entries[key] = edit
            grid.addWidget(edit, r, c * 2 + 1)
        layout.addWidget(body, stretch=1)

        btn_apply = QPushButton("Appliquer ces paramètres")
        btn_apply.clicked.connect(self._a_apply)
        layout.addWidget(btn_apply, alignment=Qt.AlignmentFlag.AlignLeft)

    def _a_fetch(self, source: str) -> None:
        name = self.a_name.text().strip()
        if not name:
            return
        self._set_busy(f"Interrogation {source} pour « {name} »…")

        def work() -> PlanetParams:
            if source == "exoclock":
                return fetch_planet_from_exoclock(name)
            return fetch_planet_from_nasa_archive(name)

        pair = run_in_thread(
            work,
            on_finished=self._a_populate,
            on_error=lambda msg: (
                QMessageBox.critical(self, "Get Planet", msg),
                self._set_busy("Recherche planète : échec."),
            ),
            parent=self,
        )
        self._keep_worker(pair)

    def _a_populate(self, pl: PlanetParams) -> None:
        for key, edit in self.a_entries.items():
            edit.setText(str(getattr(pl, key)))
        self.planet = pl
        self.a_name.setText(pl.name or self.a_name.text())
        self._set_busy(f"Planète « {pl.name} » chargée ({pl.source}).")

    def _a_apply(self) -> bool:
        try:
            d: dict[str, Any] = {}
            for key, edit in self.a_entries.items():
                if key in ("name", "source"):
                    d[key] = edit.text()
                else:
                    d[key] = float(edit.text())
            self.planet = PlanetParams.from_dict(d)
            self._set_busy(f"Paramètres système appliqués : {self.planet.name}.")
            return True
        except ValueError as exc:
            QMessageBox.critical(self, "Erreur valeur", str(exc))
            return False

    def _a_save_file(self) -> None:
        if not self._a_apply():
            return
        path = get_save_file_name(
            self,
            "Enregistrer paramètres planète",
            str(work_subdir("planets")),
            "JSON (*.json)",
        )
        if not path:
            return
        Path(path).write_text(json.dumps(self.planet.to_dict(), indent=2), encoding="utf-8")

    def _a_load_file(self) -> None:
        path = get_open_file_name(
            self,
            "Charger paramètres planète",
            str(work_subdir("planets")),
            "JSON (*.json);;Tous (*.*)",
        )
        if not path:
            return
        try:
            pl = PlanetParams.from_dict(json.loads(Path(path).read_text(encoding="utf-8")))
            self._a_populate(pl)
        except Exception as exc:
            QMessageBox.critical(self, "Chargement", str(exc))

    # ── A. Satellite Data (widget tab_b ; 1ᵉʳ onglet UI) ───────────────────
    def _build_tab_b(self) -> None:
        layout = QVBoxLayout(self.tab_b)
        head = QGroupBox("1. Rechercher des fichiers TESS / Kepler / K2 (lightkurve → MAST)")
        row = QHBoxLayout(head)
        row.addWidget(QLabel("Cible :"))
        self.b_target = QLineEdit("Toi-216")
        row.addWidget(self.b_target)
        row.addWidget(QLabel("Mission :"))
        self.b_mission = QComboBox()
        self.b_mission.addItems(["", "TESS", "Kepler", "K2"])
        row.addWidget(self.b_mission)
        btn = QPushButton("Get List Satellite Files")
        btn.clicked.connect(self._b_search)
        row.addWidget(btn)
        row.addStretch(1)
        layout.addWidget(head)

        list_box = QGroupBox("2. Sélectionner et télécharger")
        list_l = QVBoxLayout(list_box)
        self.b_table = QTableWidget(0, 6)
        self.b_table.setHorizontalHeaderLabels(
            ["ok", "mission", "author", "year", "exptime", "target_name"]
        )
        self.b_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.b_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.b_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.b_table.cellDoubleClicked.connect(self._b_toggle_ok)
        list_l.addWidget(self.b_table)
        layout.addWidget(list_box, stretch=1)

        btn_row = QHBoxLayout()
        btn_all = QPushButton("Tout cocher")
        btn_all.clicked.connect(lambda: self._b_set_all(True))
        btn_none = QPushButton("Tout décocher")
        btn_none.clicked.connect(lambda: self._b_set_all(False))
        btn_dl = QPushButton("Télécharger sélection")
        btn_dl.clicked.connect(self._b_download)
        btn_row.addWidget(btn_all)
        btn_row.addWidget(btn_none)
        btn_row.addWidget(btn_dl)
        btn_row.addStretch(1)
        layout.addLayout(btn_row)

    def _b_search(self) -> None:
        target = self.b_target.text().strip()
        mission = self.b_mission.currentText().strip() or None
        if not target:
            QMessageBox.warning(self, "Cible manquante", "Renseignez un nom de cible.")
            return
        self._set_busy(f"Recherche MAST pour « {target} »…")
        self.b_table.setRowCount(0)
        self._sat_rows = []

        def work() -> list[dict[str, Any]]:
            return list_satellite_lightcurves(target, mission=mission)

        pair = run_in_thread(
            work,
            on_finished=self._b_fill,
            on_error=lambda msg: (
                QMessageBox.critical(self, "Recherche MAST", msg),
                self._set_busy("Erreur recherche MAST."),
            ),
            parent=self,
        )
        self._keep_worker(pair)

    def _b_fill(self, rows: list[dict[str, Any]]) -> None:
        self._sat_rows = rows
        self.b_table.setRowCount(len(rows))
        for i, r in enumerate(rows):
            vals = (
                "✓" if r.get("ok") else "",
                str(r.get("mission", "")),
                str(r.get("author", "")),
                str(r.get("year", "")),
                str(r.get("exptime", "")),
                str(r.get("target_name", "")),
            )
            for c, v in enumerate(vals):
                self.b_table.setItem(i, c, QTableWidgetItem(v))
        self._set_busy(f"{len(rows)} fichier(s) trouvé(s) sur MAST.")

    def _b_toggle_ok(self, row: int, _col: int) -> None:
        item = self.b_table.item(row, 0)
        if item is None:
            return
        item.setText("" if item.text() else "✓")

    def _b_set_all(self, ok: bool) -> None:
        mark = "✓" if ok else ""
        for r in range(self.b_table.rowCount()):
            item = self.b_table.item(r, 0)
            if item is not None:
                item.setText(mark)

    def _b_download(self) -> None:
        selected: list[int] = []
        for r in range(self.b_table.rowCount()):
            item = self.b_table.item(r, 0)
            if item and item.text():
                if r < len(self._sat_rows):
                    selected.append(int(self._sat_rows[r]["index"]))
                else:
                    selected.append(r)
        if not selected:
            QMessageBox.information(
                self,
                "Aucune sélection",
                "Cochez au moins une ligne (double-clic) puis Télécharger.",
            )
            return
        out_dir = work_subdir("1_RawFiles") / self.b_target.text().strip().replace(" ", "_")

        def work() -> list[str]:
            saved: list[str] = []
            for idx in selected:
                p = download_satellite_lightcurve(idx, out_dir)
                saved.append(str(p))
            return saved

        self._set_busy("Téléchargement MAST…")
        pair = run_in_thread(
            work,
            on_finished=lambda saved: (
                QMessageBox.information(
                    self,
                    "Téléchargement",
                    f"{len(saved)} LC enregistrées :\n{out_dir}",
                ),
                self._set_busy(f"Téléchargements terminés ({len(saved)})."),
            ),
            on_error=lambda msg: QMessageBox.critical(self, "Téléchargement", msg),
            parent=self,
        )
        self._keep_worker(pair)

    # ── B. NASA / AAVSO (widget tab_c ; 2ᵉ onglet UI) ──────────────────────
    def _build_tab_c(self) -> None:
        layout = QVBoxLayout(self.tab_c)
        info = QLabel(
            "Télécharger des observations AAVSO via NASA Exoplanet Watch.\n"
            "Pour le moment, on s'appuie sur les fichiers HOPS-compatibles "
            "(time, flux, flux_err).\n"
            "Téléversez vos propres fichiers ou un export AAVSO/HOPS pour les "
            "inclure dans le pipeline."
        )
        info.setWordWrap(True)
        layout.addWidget(info)
        row = QHBoxLayout()
        btn_imp = QPushButton("Importer fichiers HOPS / AAVSO…")
        btn_imp.clicked.connect(self._c_import_files)
        btn_open = QPushButton("Ouvrir le dossier 1_RawFiles…")
        btn_open.clicked.connect(lambda: _open_folder(work_subdir("1_RawFiles")))
        row.addWidget(btn_imp)
        row.addWidget(btn_open)
        row.addStretch(1)
        layout.addLayout(row)
        self.c_imported = QLabel("Aucun fichier importé.")
        self.c_imported.setStyleSheet(muted_label_qss())
        layout.addWidget(self.c_imported)
        layout.addStretch(1)

    def _c_import_files(self) -> None:
        paths = get_open_file_names(
            self,
            "Fichiers AAVSO / HOPS (time flux flux_err)",
            str(work_subdir("1_RawFiles")),
            "HOPS/AAVSO (*.txt *.csv *.dat);;Tous (*.*)",
        )
        if not paths:
            return
        dest = work_subdir("1_RawFiles") / "imports"
        dest.mkdir(parents=True, exist_ok=True)
        n = 0
        for p in paths:
            try:
                lc = read_lightcurve_csv(Path(p))
                out = dest / (Path(p).stem + ".csv")
                arr = np.column_stack([lc["time"], lc["flux"], lc["flux_err"]])
                np.savetxt(
                    out,
                    arr,
                    delimiter=",",
                    header="time_bjd_tdb,flux,flux_err",
                    comments="",
                )
                n += 1
            except Exception as exc:
                logger.exception("Import %s impossible : %s", p, exc)
        self.c_imported.setText(f"{n} fichier(s) importé(s) dans {dest}")

    # ── D. Prepare Data ───────────────────────────────────────────────────
    def _build_tab_d(self) -> None:
        layout = QVBoxLayout(self.tab_d)
        top = QGroupBox("1. Charger une light-curve")
        top_l = QHBoxLayout(top)
        btn = QPushButton("Charger fichier .csv / .txt")
        btn.clicked.connect(self._d_load_lc)
        top_l.addWidget(btn)
        self.d_lc_label = QLabel("Aucun fichier")
        self.d_lc_label.setStyleSheet(muted_label_qss())
        top_l.addWidget(self.d_lc_label)
        top_l.addStretch(1)
        layout.addWidget(top)

        opts = QGroupBox("2. Découpage par cycle (transits attendus)")
        opts_l = QHBoxLayout(opts)
        opts_l.addWidget(QLabel("Demi-fenêtre (heures) :"))
        self.d_window = QDoubleSpinBox()
        self.d_window.setRange(0.5, 48.0)
        self.d_window.setValue(6.0)
        self.d_window.setDecimals(1)
        opts_l.addWidget(self.d_window)
        opts_l.addWidget(QLabel("Ordre polynôme baseline :"))
        self.d_detrend = QSpinBox()
        self.d_detrend.setRange(0, 4)
        self.d_detrend.setValue(2)
        opts_l.addWidget(self.d_detrend)
        btn_slice = QPushButton("Découper en cycles")
        btn_slice.clicked.connect(self._d_slice)
        opts_l.addWidget(btn_slice)
        opts_l.addStretch(1)
        layout.addWidget(opts)

        list_box = QGroupBox("3. Cycles trouvés")
        list_l = QVBoxLayout(list_box)
        self.d_table = QTableWidget(0, 4)
        self.d_table.setHorizontalHeaderLabels(["cycle", "t_expected", "n_points", "file"])
        self.d_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.d_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.d_table.itemSelectionChanged.connect(self._d_plot_selected)
        list_l.addWidget(self.d_table)
        layout.addWidget(list_box, stretch=1)

        btn_open = QPushButton("Ouvrir 2_MidtimesFiles…")
        btn_open.clicked.connect(lambda: _open_folder(work_subdir("2_MidtimesFiles")))
        layout.addWidget(btn_open, alignment=Qt.AlignmentFlag.AlignLeft)

    def _d_load_lc(self) -> None:
        path = get_open_file_name(
            self,
            "Light-curve (time, flux, flux_err)",
            str(work_subdir("1_RawFiles")),
            "CSV/TXT (*.csv *.txt *.dat);;Tous (*.*)",
        )
        if not path:
            return
        try:
            lc = read_lightcurve_csv(Path(path))
            self.raw_lc = lc
            self.raw_lc_path = Path(path)
            self.d_lc_label.setText(Path(path).name)
            self.d_lc_label.setStyleSheet("")
            self._set_busy(f"LC chargée : {len(lc['time'])} points.")
            self._e_show_segment_preview(
                {"cycle": 0, "time": lc["time"], "flux": lc["flux"]},
                title=Path(path).name,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Lecture LC", str(exc))

    def _d_slice(self) -> None:
        if self.raw_lc is None or self.raw_lc_path is None:
            QMessageBox.warning(self, "LC manquante", "Chargez d'abord une light-curve.")
            return
        if not self._a_apply():
            return
        window_h = float(self.d_window.value())
        detrend = int(self.d_detrend.value())
        f, fe = detrend_and_normalize(
            self.raw_lc["time"],
            self.raw_lc["flux"],
            self.raw_lc["flux_err"],
            None,
            poly_order=detrend,
        )
        segments = slice_transits(
            self.raw_lc["time"],
            f,
            fe,
            t0_bjd=self.planet.t0_bjd,
            period_d=self.planet.period_d,
            selection_hours=window_h,
            duration_d=self.planet.duration_d,
        )
        if not segments:
            QMessageBox.information(
                self,
                "Aucun transit",
                "Aucun transit attendu n'a assez de points dans la fenêtre.",
            )
            return
        out_dir = work_subdir("2_MidtimesFiles") / Path(self.raw_lc_path).stem
        out_dir.mkdir(parents=True, exist_ok=True)
        self.segments = segments
        self.segment_paths = []
        self.d_table.setRowCount(0)
        for seg in segments:
            p = save_transit_segment(seg, out_dir)
            self.segment_paths.append(p)
            row = self.d_table.rowCount()
            self.d_table.insertRow(row)
            vals = (
                str(seg["cycle"]),
                f"{seg['t_expected']:.5f}",
                str(len(seg["time"])),
                str(p),
            )
            for c, v in enumerate(vals):
                self.d_table.setItem(row, c, QTableWidgetItem(v))
        self._set_busy(f"{len(segments)} cycle(s) sauvegardé(s) dans {out_dir}")
        if segments:
            self.e_viewer.set_data_segments(segments, select_index=0)

    def _d_plot_selected(self) -> None:
        rows = self.d_table.selectionModel().selectedRows() if self.d_table.selectionModel() else []
        if not rows or not self.segments:
            return
        idx = rows[0].row()
        if 0 <= idx < len(self.segments):
            self.e_viewer.set_data_segments(self.segments, select_index=idx)

    # ── E. Transit Fitter (viewer données / modèle / résidus) ─────────────
    def _build_tab_e(self) -> None:
        layout = QVBoxLayout(self.tab_e)
        cfg = QGroupBox("1. Réglages du fit")
        form = QFormLayout(cfg)
        self.e_filter = QComboBox()
        self.e_filter.addItems(list(SUPPORTED_FILTERS))
        self.e_filter.setCurrentText("TESS")
        form.addRow("Filtre :", self.e_filter)
        self.e_exp = QDoubleSpinBox()
        self.e_exp.setRange(0.0, 3600.0)
        self.e_exp.setDecimals(1)
        form.addRow("Exposition (s) :", self.e_exp)
        self.e_detrend = QSpinBox()
        self.e_detrend.setRange(0, 4)
        self.e_detrend.setValue(1)
        form.addRow("Detrend ordre :", self.e_detrend)
        chk_row = QHBoxLayout()
        self.e_fit_rp = QCheckBox("fit Rp/Rs")
        self.e_fit_rp.setChecked(True)
        self.e_fit_a = QCheckBox("fit a/Rs")
        self.e_fit_inc = QCheckBox("fit inc.")
        chk_row.addWidget(self.e_fit_rp)
        chk_row.addWidget(self.e_fit_a)
        chk_row.addWidget(self.e_fit_inc)
        form.addRow(chk_row)
        self.e_live = QSpinBox()
        self.e_live.setRange(10, 2000)
        self.e_live.setValue(200)
        form.addRow("live points :", self.e_live)
        self.e_dlogz = QDoubleSpinBox()
        self.e_dlogz.setRange(0.01, 5.0)
        self.e_dlogz.setValue(0.5)
        self.e_dlogz.setDecimals(2)
        form.addRow("dlogz :", self.e_dlogz)
        layout.addWidget(cfg)

        row = QHBoxLayout()
        btn_folder = QPushButton("Charger dossier de cycles…")
        btn_folder.clicked.connect(self._e_load_folder)
        btn_run = QPushButton("Lancer fits (batman+ultranest)")
        btn_run.clicked.connect(self._e_run_fits)
        btn_save = QPushButton("Enregistrer mid-times…")
        btn_save.clicked.connect(self._e_save_midtimes)
        btn_prior = QPushButton("Overlay batman (prior)")
        btn_prior.setToolTip("Trace le modèle batman des paramètres planète sur le cycle affiché.")
        btn_prior.clicked.connect(self._e_overlay_batman_prior)
        row.addWidget(btn_folder)
        row.addWidget(btn_run)
        row.addWidget(btn_save)
        row.addWidget(btn_prior)
        row.addStretch(1)
        layout.addLayout(row)

        self.e_progress = QProgressBar()
        self.e_progress.setRange(0, 100)
        self.e_progress.setValue(0)
        self.e_progress.setFormat("%v / %m — %p%")
        self.e_progress.setTextVisible(True)
        layout.addWidget(self.e_progress)

        split = QSplitter(Qt.Orientation.Vertical)
        list_box = QGroupBox("2. Résultats")
        list_l = QVBoxLayout(list_box)
        self.e_table = QTableWidget(0, 7)
        self.e_table.setHorizontalHeaderLabels(
            ["cycle", "t0_bjd", "err_minus", "err_plus", "rp_over_rs", "chi2_red", "n_points"]
        )
        self.e_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.e_table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.e_table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.e_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.e_table.itemSelectionChanged.connect(self._e_on_result_select)
        list_l.addWidget(self.e_table)
        split.addWidget(list_box)

        plot_box = QGroupBox("3. Données + modèle + résidus")
        plot_l = QVBoxLayout(plot_box)
        self.e_viewer = TransitFitViewer(title="Transit Fitter")
        self.e_viewer.cycle_changed.connect(self._e_on_viewer_cycle)
        plot_l.addWidget(self.e_viewer)
        split.addWidget(plot_box)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 2)
        layout.addWidget(split, stretch=1)

    def _e_show_segment_preview(self, seg: dict, *, title: str = "") -> None:
        """Aperçu d'une seule LC (import C) dans le viewer E."""
        payload = {
            "cycle": int(seg.get("cycle", 0)),
            "time": np.asarray(seg["time"], dtype=float),
            "flux": np.asarray(seg["flux"], dtype=float),
        }
        self.e_viewer.set_data_segments([payload], select_index=0)
        if title:
            self.e_viewer.plot_main.setTitle(title)

    def _e_load_folder(self) -> None:
        d = get_existing_directory(
            self, "Dossier des cycles (étape D)", str(work_subdir("2_MidtimesFiles"))
        )
        if not d:
            return
        files = sorted(Path(d).glob("cycle_*.csv"))
        if not files:
            QMessageBox.information(self, "Aucun cycle", f"Aucun cycle_*.csv dans {d}")
            return
        self.segment_paths = files
        self.segments = []
        self.fit_results = []
        self.e_table.setRowCount(0)
        for fp in files:
            try:
                lc = read_lightcurve_csv(fp)
                stem = fp.stem
                try:
                    cycle = int(stem.split("_")[-1])
                except Exception:
                    cycle = 0
                self.segments.append(
                    {
                        "cycle": cycle,
                        "t_expected": float(np.median(lc["time"])),
                        "time": lc["time"],
                        "flux": lc["flux"],
                        "flux_err": lc["flux_err"],
                    }
                )
            except Exception as exc:
                logger.exception("Lecture %s impossible : %s", fp, exc)
        self._set_busy(f"{len(self.segments)} cycle(s) chargé(s) depuis {d}")
        if self.segments:
            self.e_viewer.set_data_segments(self.segments, select_index=0)

    def _e_run_fits(self) -> None:
        if not self.segments:
            QMessageBox.warning(self, "Aucun cycle", "Chargez ou découpez des cycles d'abord.")
            return
        if not self._a_apply():
            return
        filt = self.e_filter.currentText()
        exp_s = float(self.e_exp.value())
        detrend = int(self.e_detrend.value())
        live = int(self.e_live.value())
        dlogz = float(self.e_dlogz.value())
        fit_rp = self.e_fit_rp.isChecked()
        fit_a = self.e_fit_a.isChecked()
        fit_inc = self.e_fit_inc.isChecked()
        planet = self.planet
        segments = list(self.segments)
        bridge = self._fit_bridge

        self.fit_results = []
        self.e_table.setRowCount(0)
        n_tot = max(len(segments), 1)
        self.e_progress.setRange(0, n_tot)
        self.e_progress.setValue(0)
        self._set_busy(f"Fit de {len(segments)} cycle(s) en cours…")

        def work() -> list[TransitFitResult]:
            results: list[TransitFitResult] = []
            n = len(segments)
            for i, seg in enumerate(segments):
                cyc = int(seg["cycle"])
                bridge.progress.emit(i, n, f"Cycle {cyc} : démarrage…")

                def _cb(msg: str, idx: int = i, total: int = n) -> None:
                    bridge.progress.emit(idx, total, msg)

                res = fit_transit_batman_ultranest(
                    time=seg["time"],
                    flux=seg["flux"],
                    flux_err=seg["flux_err"],
                    planet=planet,
                    cycle=cyc,
                    filter_ui=filt,
                    fit_rp=fit_rp,
                    fit_a_rs=fit_a,
                    fit_inc=fit_inc,
                    detrend_order=detrend,
                    exp_time_s=exp_s,
                    min_num_live_points=live,
                    dlogz=dlogz,
                    progress_callback=_cb,
                )
                results.append(res)
                bridge.cycle_done.emit(res)
                bridge.progress.emit(i + 1, n, f"Cycle {cyc} : OK")
            return results

        pair = run_in_thread(
            work,
            on_finished=self._e_on_fits_done,
            on_error=lambda msg: (
                QMessageBox.critical(self, "Fit", msg),
                self._set_busy("Fit : échec."),
                self.e_progress.setValue(0),
            ),
            parent=self,
        )
        self._keep_worker(pair)

    def _e_on_fit_progress(self, current: int, total: int, message: str) -> None:
        if total > 0:
            self.e_progress.setMaximum(total)
            self.e_progress.setValue(min(max(current, 0), total))
        self._set_busy(message)

    def _e_on_cycle_done(self, res: TransitFitResult) -> None:
        # Aperçu progressif (la table est reconstruite proprement dans _e_on_fits_done).
        preview = list(self.fit_results) + [res]
        self.e_viewer.set_fit_results(preview, select_index=len(preview) - 1)
        self._set_busy(
            f"Cycle {res.cycle} terminé ({len(preview)}/{self.e_progress.maximum()})."
        )

    def _e_on_fits_done(self, results: list[TransitFitResult]) -> None:
        self.fit_results = list(results)
        self.e_table.setRowCount(0)
        for res in self.fit_results:
            self._e_add_row(res)
        self.e_progress.setValue(self.e_progress.maximum())
        self._set_busy(f"Fits terminés : {len(self.fit_results)} résultat(s).")
        if self.fit_results:
            self.e_viewer.set_fit_results(self.fit_results, select_index=0)
            self.e_table.blockSignals(True)
            self.e_table.selectRow(0)
            self.e_table.blockSignals(False)

    def _e_overlay_batman_prior(self) -> None:
        """Overlay modèle batman (éphémérides planète) sur le cycle affiché."""
        if not self._a_apply():
            return
        idx = self.e_viewer.current_index()
        if idx < 0 or idx >= len(self.segments):
            QMessageBox.information(self, "Overlay", "Aucun cycle affiché.")
            return
        seg = self.segments[idx]
        t = np.asarray(seg["time"], dtype=float)
        f = np.asarray(seg["flux"], dtype=float)
        pl = self.planet
        t0 = float(pl.t0_bjd)
        if pl.period_d > 0:
            # Centre le transit attendu sur la fenêtre
            t_mid = float(np.median(t))
            n_est = round((t_mid - t0) / pl.period_d)
            t0 = t0 + n_est * pl.period_d
        try:
            model = _batman_lightcurve(
                t,
                t0=t0,
                period=float(pl.period_d) or 1.0,
                rp=float(pl.rp_over_rs) or 0.1,
                a_rs=float(pl.sma_over_rs) or 10.0,
                inc=float(pl.inclination_deg) or 90.0,
                ecc=float(pl.eccentricity) or 0.0,
                omega=float(pl.arg_periastron_deg) or 90.0,
                u_ldc=[0.5, 0.0, 0.0, 0.0],
                limb_dark="nonlinear",
                exp_time=float(self.e_exp.value()),
            )
        except Exception as exc:
            QMessageBox.critical(self, "batman", str(exc))
            return
        # Normalise le modèle sur la médiane hors-transit approximative
        med = float(np.nanmedian(f))
        if np.isfinite(med) and med != 0:
            model = model * med
        fake = TransitFitResult(
            cycle=int(seg.get("cycle", 0)),
            t0_bjd=t0,
            t0_err_minus=0.0,
            t0_err_plus=0.0,
            rp_over_rs=float(pl.rp_over_rs) or 0.1,
            rp_over_rs_err=0.0,
            chi2_red=float("nan"),
            n_points=len(t),
            detrend_order=0,
            time_bjd=t,
            flux_obs=f,
            flux_model=model,
            residual=f - model,
        )
        self.e_viewer.set_fit_results([fake], select_index=0)
        self._set_busy(f"Overlay batman prior — cycle {fake.cycle}, T0≈{t0:.6f}")

    def _e_add_row(self, res: TransitFitResult) -> None:
        row = self.e_table.rowCount()
        self.e_table.insertRow(row)
        vals = (
            str(res.cycle),
            f"{res.t0_bjd:.6f}",
            f"{res.t0_err_minus * 24 * 60:.2f}m",
            f"{res.t0_err_plus * 24 * 60:.2f}m",
            f"{res.rp_over_rs:.5f}",
            f"{res.chi2_red:.2f}",
            str(res.n_points),
        )
        for c, v in enumerate(vals):
            self.e_table.setItem(row, c, QTableWidgetItem(v))

    def _e_on_result_select(self) -> None:
        rows = self.e_table.selectionModel().selectedRows() if self.e_table.selectionModel() else []
        if not rows:
            return
        idx = rows[0].row()
        if self.fit_results and 0 <= idx < len(self.fit_results):
            self.e_viewer.select_index(idx)
            return
        if 0 <= idx < len(self.segments):
            self.e_viewer.set_data_segments(self.segments, select_index=idx)

    def _e_on_viewer_cycle(self, index: int) -> None:
        """Synchronise la sélection tableau ↔ combo Cycle N."""
        if not self.fit_results:
            return
        if 0 <= index < self.e_table.rowCount():
            self.e_table.blockSignals(True)
            self.e_table.selectRow(index)
            self.e_table.blockSignals(False)

    def _e_save_midtimes(self) -> None:
        if not self.fit_results:
            return
        out = get_save_file_name(
            self,
            "Enregistrer mid-times",
            str(
                work_subdir("3_MidTimes")
                / f"midtimes_{self.planet.name.replace(' ', '_') or 'planet'}.csv"
            ),
            "CSV (*.csv)",
        )
        if not out:
            return
        save_midtimes(self.fit_results, Path(out))
        self._set_busy(f"{len(self.fit_results)} mid-time(s) enregistrés : {out}")

    # ── F. Transit Merger ─────────────────────────────────────────────────
    def _planet_ready_for_ephemeris(self) -> bool:
        """True si l'onglet C semble avoir une planète catalogue (pas le défaut P=1)."""
        pl = self.planet
        name = (pl.name or "").strip()
        source = (pl.source or "").strip()
        if not name or pl.period_d <= 0:
            return False
        # Défaut PlanetParams : period_d=1.0, source vide — cause du scramble O–C.
        if abs(float(pl.period_d) - 1.0) < 1e-12 and not source:
            return False
        return True

    def _remind_get_planet(self, action: str) -> bool:
        """Rappel Get Planet avant fusion / fit. Retourne False si l'utilisateur annule."""
        if not self._a_apply():
            return False
        if self._planet_ready_for_ephemeris():
            return True
        reply = QMessageBox.warning(
            self,
            "Get Planet recommandé",
            f"Avant de {action}, chargez la planète via l'onglet « C. Get Planet » "
            f"(P et T0 catalogue), puis « Appliquer ».\n\n"
            f"Actuel : name={self.planet.name!r}, P={self.planet.period_d:.6f} j, "
            f"source={self.planet.source!r}.\n\n"
            "Continuer quand même ?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        return reply == QMessageBox.StandardButton.Yes

    def _build_tab_f(self) -> None:
        layout = QVBoxLayout(self.tab_f)
        hint = QLabel(
            "Rappel : appliquez « C. Get Planet » (P/T0 catalogue) avant Fusionner — "
            "la fusion réassigne les cycles avec P."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(muted_label_qss() + "font-style: italic;")
        layout.addWidget(hint)
        row = QHBoxLayout()
        btn_a = QPushButton("Charger fichier mid-times A…")
        btn_a.clicked.connect(lambda: self._f_load("a"))
        btn_b = QPushButton("Charger fichier mid-times B…")
        btn_b.clicked.connect(lambda: self._f_load("b"))
        btn_merge = QPushButton("Fusionner A + B")
        btn_merge.clicked.connect(self._f_merge)
        btn_save = QPushButton("Enregistrer fusion…")
        btn_save.clicked.connect(self._f_save)
        row.addWidget(btn_a)
        row.addWidget(btn_b)
        row.addWidget(btn_merge)
        row.addWidget(btn_save)
        row.addStretch(1)
        layout.addLayout(row)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.f_table_a = self._make_merger_table("A")
        self.f_table_b = self._make_merger_table("B")
        split.addWidget(self._wrap_table_group("A", self.f_table_a))
        split.addWidget(self._wrap_table_group("B", self.f_table_b))
        layout.addWidget(split, stretch=1)
        self.f_table_m = self._make_merger_table("Fusion")
        layout.addWidget(self._wrap_table_group("Fusion", self.f_table_m), stretch=1)

    @staticmethod
    def _wrap_table_group(title: str, table: QTableWidget) -> QGroupBox:
        box = QGroupBox(title)
        lay = QVBoxLayout(box)
        lay.addWidget(table)
        return box

    def _make_merger_table(self, _title: str) -> QTableWidget:
        table = QTableWidget(0, 5)
        table.setHorizontalHeaderLabels(
            ["ok", "cycle", "midtime", "err_minus", "err_plus"]
        )
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        return table

    def _f_fill_table(self, table: QTableWidget, rows: list[dict[str, Any]]) -> None:
        table.setRowCount(0)
        for r in rows:
            row = table.rowCount()
            table.insertRow(row)
            vals = (
                "✓" if r.get("ok", 1) else "",
                str(r.get("cycle", 0)),
                f"{r.get('transit_midtime', 0.0):.6f}",
                f"{r.get('transit_midtime_min', 0.0):.6f}",
                f"{r.get('transit_midtime_plus', 0.0):.6f}",
            )
            for c, v in enumerate(vals):
                table.setItem(row, c, QTableWidgetItem(v))

    def _f_load(self, which: str) -> None:
        path = get_open_file_name(
            self,
            f"Mid-times {which.upper()}",
            str(work_subdir("3_MidTimes")),
            "CSV (*.csv);;Tous (*.*)",
        )
        if not path:
            return
        try:
            rows = load_midtimes(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Lecture", str(exc))
            return
        self._merger_data[which] = rows
        table = self.f_table_a if which == "a" else self.f_table_b
        self._f_fill_table(table, rows)
        self._set_busy(f"{len(rows)} ligne(s) chargée(s) dans {which.upper()}.")

    def _f_merge(self) -> None:
        if not self._remind_get_planet("fusionner les mid-times"):
            return
        try:
            merged = merge_midtimes(
                self._merger_data["a"],
                self._merger_data["b"],
                period_d=self.planet.period_d,
            )
        except ValueError as exc:
            QMessageBox.critical(self, "Fusion mid-times", str(exc))
            return
        self._merger_data["m"] = merged
        self.merger_rows = merged
        self._f_fill_table(self.f_table_m, merged)
        self._set_busy(
            f"Fusion : {len(merged)} ligne(s) (P={self.planet.period_d:.8f} j)."
        )

    def _f_save(self) -> None:
        if not self.merger_rows:
            QMessageBox.information(self, "Fusion", "Aucune fusion à enregistrer.")
            return
        path = get_save_file_name(
            self,
            "Enregistrer fusion",
            str(work_subdir("3_MidTimes") / "midtimes_merged.csv"),
            "CSV (*.csv)",
        )
        if not path:
            return
        cols = [
            "ok",
            "cycle",
            "transit_midtime",
            "transit_midtime_min",
            "transit_midtime_plus",
        ]
        with Path(path).open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in self.merger_rows:
                w.writerow({k: r.get(k, "") for k in cols})
        self._set_busy(f"Fusion enregistrée : {path}")

    # ── G. TTV (O−C) ──────────────────────────────────────────────────────
    def _build_tab_g(self) -> None:
        layout = QVBoxLayout(self.tab_g)
        hint = QLabel(
            "Rappel : « C. Get Planet » avant Fusion (F) et Fit O–C — "
            "vérifiez que les cycles du CSV correspondent à la bonne période."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet(muted_label_qss() + "font-style: italic;")
        layout.addWidget(hint)
        row = QHBoxLayout()
        btn_load = QPushButton("Charger mid-times…")
        btn_load.clicked.connect(self._g_load)
        row.addWidget(btn_load)
        row.addWidget(QLabel("Modèle :"))
        self.g_model = QComboBox()
        self.g_model.addItems(["linear", "quadratic", "pdot", "sin"])
        row.addWidget(self.g_model)
        btn_fit = QPushButton("Fit O-C")
        btn_fit.clicked.connect(self._g_fit)
        btn_save = QPushButton("Enregistrer résultat…")
        btn_save.clicked.connect(self._g_save)
        btn_help = QPushButton("Aide (manuel)…")
        btn_help.clicked.connect(
            lambda: open_user_manual_chapter(
                "48-workflow-exoplanetpie-natif", self.window()
            )
        )
        row.addWidget(btn_fit)
        row.addWidget(btn_save)
        row.addStretch(1)
        row.addWidget(btn_help)
        layout.addLayout(row)

        self.g_viewer = TTVViewer(title="TTV / O − C")
        layout.addWidget(self.g_viewer, stretch=1)
        self.g_summary = QLabel("")
        self.g_summary.setStyleSheet(muted_label_qss())
        self.g_summary.setWordWrap(True)
        layout.addWidget(self.g_summary)

    def _g_load(self) -> None:
        path = get_open_file_name(
            self,
            "Mid-times à analyser",
            str(work_subdir("3_MidTimes")),
            "CSV (*.csv);;Tous (*.*)",
        )
        if not path:
            return
        try:
            self._g_rows = load_midtimes(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Lecture", str(exc))
            return
        self._set_busy(f"TTV : {len(self._g_rows)} mid-times chargés.")

    def _g_fit(self) -> None:
        if not self._g_rows:
            QMessageBox.warning(
                self, "Aucun mid-time", "Chargez d'abord un fichier mid-times."
            )
            return
        if not self._remind_get_planet("lancer le fit O–C"):
            return
        try:
            result = fit_ttv(self._g_rows, model=self.g_model.currentText())
        except Exception as exc:
            QMessageBox.critical(self, "Fit O-C", str(exc))
            return
        self.last_ttv_result = result
        yerr = [
            0.5
            * (
                float(r.get("transit_midtime_min", 0.001))
                + float(r.get("transit_midtime_plus", 0.001))
            )
            * 24
            * 60
            for r in self._g_rows[: len(result.cycles)]
        ]
        title = (
            f"{self.planet.name or 'TTV'} — modèle {result.model}, "
            f"χ²_r = {result.chi2_red:.2f}, RMS = {result.rms_minutes:.2f} min"
        )
        self.g_viewer.plot_external_data(
            result.cycles,
            result.o_minus_c_d * 24 * 60,
            yerr,
            title=title,
            oc_in_minutes=True,
        )
        extra = ", ".join(f"{k} = {v:.6g}" for k, v in result.extra.items())
        self.g_summary.setText(
            f"P = {result.period_d:.8f} j ; T0 = {result.t0_bjd:.6f} BJD ; "
            f"{extra if extra else 'aucun paramètre supplémentaire'}"
        )
        self._set_busy(f"Fit TTV ({result.model}) terminé.")

    def _g_save(self) -> None:
        if self.last_ttv_result is None:
            return
        path = get_save_file_name(
            self,
            "Enregistrer résultat TTV",
            str(
                work_subdir("4_TTV")
                / f"ttv_{self.planet.name.replace(' ', '_') or 'planet'}_{self.last_ttv_result.model}.json"
            ),
            "JSON (*.json)",
        )
        if not path:
            return
        save_ttv_result(self.last_ttv_result, Path(path))
        self._set_busy(f"Résultat TTV sauvegardé : {path}")

    # ── H. Visualizer ─────────────────────────────────────────────────────
    def _build_tab_h(self) -> None:
        layout = QVBoxLayout(self.tab_h)
        row = QHBoxLayout()
        btn_load = QPushButton("Get TTV Analysis Result…")
        btn_load.clicked.connect(self._h_load)
        btn_perio = QPushButton("Périodogramme…")
        btn_perio.clicked.connect(self._h_open_periodogram)
        btn_lc = QPushButton("LC Markers…")
        btn_lc.clicked.connect(self._h_open_lc_markers)
        row.addWidget(btn_load)
        row.addWidget(btn_perio)
        row.addWidget(btn_lc)
        row.addStretch(1)
        layout.addLayout(row)

        self.h_summary = QLabel("")
        self.h_summary.setStyleSheet(muted_label_qss())
        self.h_summary.setWordWrap(True)
        layout.addWidget(self.h_summary)

        self.h_viewer = TTVViewer(title="Visualizer TTV")
        layout.addWidget(self.h_viewer, stretch=1)

        self.h_periodogram = PeriodogramViewer()
        layout.addWidget(self.h_periodogram, stretch=1)
        self.h_periodogram.setVisible(False)

    def _h_load(self) -> None:
        path = get_open_file_name(
            self,
            "Résultat TTV (.json)",
            str(work_subdir("4_TTV")),
            "JSON (*.json);;Tous (*.*)",
        )
        if not path:
            return
        try:
            result = load_ttv_result(Path(path))
        except Exception as exc:
            QMessageBox.critical(self, "Visualiser TTV", str(exc))
            return
        self.h_periodogram.setVisible(False)
        self.h_viewer.setVisible(True)
        title = (
            f"{Path(path).stem} — modèle {result.model}, "
            f"χ²_r = {result.chi2_red:.2f}, RMS = {result.rms_minutes:.2f} min"
        )
        self.h_viewer.plot_external_data(
            result.cycles,
            result.o_minus_c_d * 24 * 60,
            title=title,
            oc_in_minutes=True,
        )
        extra = ", ".join(f"{k} = {v:.6g}" for k, v in result.extra.items())
        self.h_summary.setText(
            f"Fichier : {path}\nP = {result.period_d:.8f} j ; T0 = {result.t0_bjd:.6f} BJD ; "
            f"{extra if extra else '∅'}"
        )
        self._set_busy(f"TTV affiché : {Path(path).name}")

    def _h_open_periodogram(self) -> None:
        """Démo / relecture : périodogramme synthétique si pas de LC, sinon LS simple."""
        self.h_viewer.setVisible(False)
        self.h_periodogram.setVisible(True)
        if self.raw_lc is not None and len(self.raw_lc.get("time", [])) > 10:
            try:
                from core.periodogram_tools import run_lomb_scargle

                period, power, best = run_lomb_scargle(
                    self.raw_lc["time"], self.raw_lc["flux"]
                )
                self.h_periodogram.plot_periodogram(
                    period, power, title=f"Lomb-Scargle (pic {best:.5f} j)"
                )
                self._set_busy(f"Périodogramme LC — meilleur pic {best:.5f} j")
                return
            except Exception as exc:
                logger.exception("Périodogramme LC : %s", exc)
        # Fallback synthétique pour smoke / UI
        period = np.linspace(0.5, 10.0, 400)
        power = np.exp(-0.5 * ((period - 3.2) / 0.25) ** 2)
        self.h_periodogram.plot_periodogram(period, power, title="Périodogramme (démo)")
        self._set_busy("Périodogramme démo affiché (chargez une LC en B/C pour un vrai LS).")

    def _h_open_lc_markers(self) -> None:
        if self.raw_lc is None:
            QMessageBox.information(
                self,
                "LC Markers",
                "Chargez d'abord une lightcurve (onglets A/B Satellite ou NASA/AAVSO).",
            )
            return
        periods = list(self.h_periodogram.markers) if self.h_periodogram.markers else []
        if not periods and self.planet.period_d > 0:
            periods = [float(self.planet.period_d)]
        if not periods:
            QMessageBox.information(
                self,
                "LC Markers",
                "Ajoutez des marqueurs dans le périodogramme (H) ou appliquez une planète (C).",
            )
            return
        dlg = LCMarkersViewer(
            self,
            self.raw_lc["time"],
            self.raw_lc["flux"],
            periods,
            t0=float(self.planet.t0_bjd) if self.planet.t0_bjd else None,
            flux_err=self.raw_lc.get("flux_err"),
            duration=float(self.planet.duration_d) if self.planet.duration_d else 0.1,
        )
        dlg.exec()


class PhotometryExoplanetsTab(QWidget):
    """Onglet : HOPS (gauche, panneau Qt/QProcess) + ExoPlanetPie (droite)."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.data_analysis_tab: ExoplanetPieWorkflowTab | None = None
        self.hops_panel: HopsPanel | None = None

        root = QVBoxLayout(self)
        root.setContentsMargins(4, 4, 4, 4)
        add_manual_help_header(root, "4-photométrie-exoplanètes", self)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        root.addWidget(splitter, stretch=1)

        # ── Gauche : HOPS intégré Qt ──────────────────────────────────────
        self.hops_panel = HopsPanel(
            self, npoap_root=Path(__file__).resolve().parent.parent
        )
        splitter.addWidget(self.hops_panel)

        # ── Droite : ExoPlanetPie ─────────────────────────────────────────
        right = QWidget()
        right_l = QVBoxLayout(right)
        right_l.setContentsMargins(2, 2, 2, 2)
        workflow_box = QGroupBox(
            "Workflow ExoPlanetPie natif (batman · ultranest · ExoTETHyS)"
        )
        wf_l = QVBoxLayout(workflow_box)
        try:
            self.data_analysis_tab = ExoplanetPieWorkflowTab(workflow_box)
            wf_l.addWidget(self.data_analysis_tab)
        except Exception as exc:
            logger.exception("ExoPlanetPie workflow indisponible")
            err = QLabel(f"ExoPlanetPie workflow indisponible :\n{exc}")
            err.setWordWrap(True)
            err.setStyleSheet("color: #C45C5C;")
            wf_l.addWidget(err)
        right_l.addWidget(workflow_box)
        splitter.addWidget(right)
        splitter.setStretchFactor(0, 2)
        splitter.setStretchFactor(1, 3)
        splitter.setSizes([420, 780])

    # Compat API (si d'autres modules appellent encore ces noms)
    def launch_hops(self) -> None:
        if self.hops_panel is not None:
            self.hops_panel.launch()

    def reset_hops(self) -> None:
        if self.hops_panel is not None:
            self.hops_panel.reset()

    def install_hops_from_zip(self) -> None:
        if self.hops_panel is not None:
            self.hops_panel.install_from_zip()
