#!/usr/bin/env bash
# ===================================================================
# NPOAP Beta 2.0 -- Installation dans l'environnement Conda "astroenv"
# (Linux)
# ===================================================================
# A placer a la racine de la distribution (main_qt.py, requirements.txt).
# Tous les profils (full, reduction, exoplanets, photometrie_exoplanetes,
# autonome, ...) utilisent le meme environnement conda "astroenv"
# (Python 3.11) et le requirements.txt fourni avec cette distribution.
# GUI : PySide6 + pyqtgraph via pip (pas conda qt). tkinter reste pour HOPS.
#
# Appel imbrique : definir NPOAP_INSTALLER_NESTED=1 pour omettre
# les invites interactives (pause / confirmation).
#
# Prerequis : Miniconda ou Anaconda ;
#   https://docs.conda.io/en/latest/miniconda.html
# Optionnel pour PHOEBE : outils de compilation
#   sudo apt install build-essential  (Debian/Ubuntu)
#   sudo dnf groupinstall "Development Tools"  (Fedora)
# Paquets Git (ex. ezpadova) : git dans le PATH
# ===================================================================

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

pause_if_needed() {
  if [[ "${NPOAP_INSTALLER_NESTED:-}" != "1" ]]; then
    read -r -p "Appuyez sur Entree pour continuer..." _
  fi
}

die() {
  echo "ERREUR: $*" >&2
  pause_if_needed
  exit 1
}

echo
echo "============================================================"
echo "  NPOAP Beta 2.0 -- Installation conda \"astroenv\" (Linux)"
echo "============================================================"
echo "  GUI Qt : main_qt.py (PySide6 + pyqtgraph, pip-only)"
echo "  HOPS   : conserver tkinter / Tcl-Tk dans astroenv"
echo
echo "Dossier : $PWD"
echo

if [[ ! -f "requirements.txt" ]]; then
  echo "ERREUR: requirements.txt introuvable."
  echo "Pour le profil autonome : copiez requirements_install_autonome.txt"
  echo "vers requirements.txt, ou lancez l'installateur autonome Linux s'il existe."
  pause_if_needed
  exit 1
fi

# --- Localiser conda ---
CONDA_EXE=""
CANDIDATES=(
  "$HOME/miniconda3/bin/conda"
  "$HOME/Miniconda3/bin/conda"
  "$HOME/anaconda3/bin/conda"
  "$HOME/Anaconda3/bin/conda"
  "$HOME/mambaforge/bin/conda"
  "$HOME/miniforge3/bin/conda"
  "/opt/conda/bin/conda"
  "/opt/miniconda3/bin/conda"
  "/opt/anaconda3/bin/conda"
  "/usr/local/miniconda3/bin/conda"
  "/usr/local/anaconda3/bin/conda"
)

for cand in "${CANDIDATES[@]}"; do
  if [[ -x "$cand" ]]; then
    CONDA_EXE="$cand"
    break
  fi
done

if [[ -z "$CONDA_EXE" ]] && command -v conda >/dev/null 2>&1; then
  CONDA_EXE="$(command -v conda)"
fi

if [[ -z "$CONDA_EXE" || ! -x "$CONDA_EXE" ]]; then
  echo "ERREUR: conda introuvable."
  echo "Installez Miniconda (Linux, Python 3.11) :"
  echo "  https://docs.conda.io/en/latest/miniconda.html"
  echo "Puis rouvrez ce script (PATH ou nouveau terminal)."
  pause_if_needed
  exit 1
fi

CONDA_ROOT="$("$CONDA_EXE" info --base 2>/dev/null || true)"
if [[ -z "${CONDA_ROOT:-}" ]]; then
  die "impossible de determiner le repertoire de base conda."
fi

echo "Conda : $CONDA_EXE"
echo "Base  : $CONDA_ROOT"
"$CONDA_EXE" --version
echo

# Conda 26+ : accepter les ToS des canaux Anaconda
echo "Acceptation des conditions conda (tos)..."
"$CONDA_EXE" tos accept --override-channels --channel https://repo.anaconda.com/pkgs/main >/dev/null 2>&1 || true
"$CONDA_EXE" tos accept --override-channels --channel https://repo.anaconda.com/pkgs/r >/dev/null 2>&1 || true

ASTRO_PY="$CONDA_ROOT/envs/astroenv/bin/python"
if [[ ! -x "$ASTRO_PY" ]]; then
  echo "Creation de l'environnement \"astroenv\" (python=3.11)..."
  if ! "$CONDA_EXE" create -n astroenv python=3.11 -y; then
    die "conda create -n astroenv a echoue."
  fi
else
  echo "Environnement \"astroenv\" deja present."
fi

# Activer astroenv (pour PATH / variables conda)
CONDA_SH="$CONDA_ROOT/etc/profile.d/conda.sh"
if [[ ! -f "$CONDA_SH" ]]; then
  die "conda.sh introuvable ($CONDA_SH)."
fi
# shellcheck source=/dev/null
source "$CONDA_SH"
if ! conda activate astroenv; then
  die "impossible d'activer astroenv."
fi

export PYTHONNOUSERSITE=1
unset PIP_USER

if ! "$ASTRO_PY" -c "import sys; raise SystemExit(0 if sys.version_info>=(3,11) else 1)" 2>/dev/null; then
  echo
  echo "ATTENTION: le Python d'astroenv est < 3.11. Commandes conseillees :"
  echo "  conda activate astroenv"
  echo "  conda install \"python>=3.11\" -y"
  echo
  if [[ "${NPOAP_INSTALLER_NESTED:-}" == "1" ]]; then
    echo "Mode imbrique : poursuite automatique du pip install."
  else
    read -r -p "Continuer quand meme pip install -r requirements.txt ? (O/N): " CONTINUE
    if [[ ! "$CONTINUE" =~ ^[Oo]$ ]]; then
      exit 1
    fi
  fi
fi

echo
echo "Mise a jour de pip..."
if ! "$ASTRO_PY" -m pip install --no-warn-script-location --upgrade pip; then
  die "mise a jour pip."
fi

echo
echo "Installation des paquets depuis requirements.txt..."
echo "(selon le profil de cette distribution -- peut prendre plusieurs minutes)"
echo "Inclut PySide6 / pyqtgraph pour la GUI Qt Beta 2.0."
echo
set +e
"$ASTRO_PY" -m pip install --no-warn-script-location -r "requirements.txt"
PIP_RC=$?
set -e

echo
echo "Verification rapide GUI / HOPS..."
if "$ASTRO_PY" -c "import PySide6, pyqtgraph; print('OK: PySide6 + pyqtgraph')" 2>/dev/null; then
  echo "OK: PySide6 + pyqtgraph importables."
else
  echo "ATTENTION: import PySide6/pyqtgraph echoue -- GUI Qt indisponible."
  echo "  Relancer : \"$ASTRO_PY\" -m pip install --no-warn-script-location \"PySide6>=6.6\" \"pyqtgraph>=0.13\""
fi

if "$ASTRO_PY" -c "import tkinter; print('OK: tkinter (HOPS)')" 2>/dev/null; then
  echo "OK: tkinter present (HOPS)."
else
  echo "ATTENTION: tkinter indisponible -- HOPS (processus externe) echouera."
  echo "  Sous Debian/Ubuntu : sudo apt install python3-tk"
  echo "  Ou reinstaller astroenv avec le Python conda officiel (tk inclus)."
fi

echo
echo "============================================================"
if [[ "$PIP_RC" -ne 0 ]]; then
  echo "  Installation pip terminee avec erreurs -- voir messages ci-dessus."
  echo "  PHOEBE : souvent build-essential / g++ / cmake requis."
else
  echo "  Installation pip reussie dans \"astroenv\" (Beta 2.0)."
fi
echo "============================================================"
echo
echo "Lancement Qt :"
echo "  conda activate astroenv"
echo "  python main_qt.py"
if [[ -x "$SCRIPT_DIR/LANCER_NPOAP_ASTROENV.sh" ]]; then
  echo "  ou : ./LANCER_NPOAP_ASTROENV.sh"
fi
echo "Repli Tk : python main.py (HOPS exige tkinter)"
echo

pause_if_needed
exit "$PIP_RC"
