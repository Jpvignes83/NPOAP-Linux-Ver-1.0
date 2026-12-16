#!/usr/bin/env bash
# ===================================================================
# NPOAP -- Lancement GUI Tk (repli) via conda "astroenv" (Linux)
# ===================================================================
# A placer a la racine de la distribution (a cote de main.py).
# HOPS exige tkinter dans astroenv.
# ===================================================================

set -u

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR" || exit 1

die() {
  echo "ERREUR: $*" >&2
  read -r -p "Appuyez sur Entree pour quitter..." _
  exit 1
}

ENTRY="main.py"
if [[ ! -f "$ENTRY" ]]; then
  die "$ENTRY introuvable dans $SCRIPT_DIR"
fi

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
  die "conda introuvable."
fi

CONDA_ROOT="$("$CONDA_EXE" info --base 2>/dev/null || true)"
[[ -n "${CONDA_ROOT:-}" ]] || die "base conda introuvable."

CONDA_SH="$CONDA_ROOT/etc/profile.d/conda.sh"
[[ -f "$CONDA_SH" ]] || die "conda.sh introuvable ($CONDA_SH)."

# shellcheck source=/dev/null
source "$CONDA_SH"
conda activate astroenv || die "astroenv introuvable -- lancez l'installateur Linux."

ASTRO_PY="$CONDA_ROOT/envs/astroenv/bin/python"
[[ -x "$ASTRO_PY" ]] || die "python astroenv introuvable."

export PYTHONNOUSERSITE=1
unset PIP_USER

echo "NPOAP Tk -- astroenv"
echo "Python : $ASTRO_PY"
"$ASTRO_PY" --version
echo "Dossier : $PWD"
echo

exec "$ASTRO_PY" "$ENTRY" "$@"
