#!/usr/bin/env bash
# ===================================================================
# NPOAP -- Lancement GUI Qt via conda "astroenv" (Linux)
# ===================================================================
# A placer a la racine de la distribution (a cote de main_qt.py).
# Prerequis : avoir lance INSTALLER_NPOAP_ASTROENV_LINUX.sh au moins une fois.
# ===================================================================

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

die() {
  echo "ERREUR: $*" >&2
  read -r -p "Appuyez sur Entree pour quitter..." _
  exit 1
}

if [[ ! -f "main_qt.py" ]]; then
  die "main_qt.py introuvable dans $SCRIPT_DIR"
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
  die "conda introuvable. Installez Miniconda puis relancez l'installateur."
fi

CONDA_ROOT="$("$CONDA_EXE" info --base 2>/dev/null || true)"
if [[ -z "${CONDA_ROOT:-}" ]]; then
  die "impossible de determiner le repertoire de base conda."
fi

CONDA_SH="$CONDA_ROOT/etc/profile.d/conda.sh"
if [[ ! -f "$CONDA_SH" ]]; then
  die "conda.sh introuvable ($CONDA_SH)."
fi

# shellcheck source=/dev/null
source "$CONDA_SH"

if ! conda activate astroenv; then
  die "environnement \"astroenv\" introuvable. Lancez INSTALLER_NPOAP_ASTROENV_LINUX.sh"
fi

ASTRO_PY="$CONDA_ROOT/envs/astroenv/bin/python"
if [[ ! -x "$ASTRO_PY" ]]; then
  die "python d'astroenv introuvable ($ASTRO_PY)."
fi

export PYTHONNOUSERSITE=1
unset PIP_USER

echo "NPOAP Qt -- astroenv"
echo "Python : $ASTRO_PY"
"$ASTRO_PY" --version
echo "Dossier : $PWD"
echo

exec "$ASTRO_PY" main_qt.py "$@"
