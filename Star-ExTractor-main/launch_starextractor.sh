#!/bin/bash

# ============================================================
# Lancement StarExtractor - environnement conda astroenv
# Chemin du script : home/jpvignes/Bureau/NPOAP-Linux-Ver-1.0-main/gui/spectroscopy_tab.py
# ============================================================

# --- Configuration initiale ---
cd "$(dirname "$0")"

PYTHONNOUSERSITE=1

PY_ASTRO=""

# ------------------------------------------------------------
# 1. Recherche de l'exécutable Python (Priorité Conda)
# ------------------------------------------------------------

# Chemin principal attendu pour Miniconda
CONDA_ROOT="$HOME/miniconda3"
ENV_NAME="astroenv"

# 1a. Tentative la plus fiable : chercher le python dans le répertoire Conda standard
PYTHON_PATH="${CONDA_ROOT}/envs/${ENV_NAME}/bin/python"

if [ -f "$PYTHON_PATH" ]; then
    PY_ASTRO="$PYTHON_PATH"
    echo "Python trouvé via chemin direct : $PY_ASTRO"
else
    # 1b. Si non trouvé, essayer de relancer avec conda run
    PY_ASTRO=$(conda run python 2>/dev/null)
    if [ -n "$PY_ASTRO" ]; then
        echo "Python trouvé via 'conda run' : $PY_ASTRO"
    else
        echo "ERREUR: Impossible de trouver un exécutable Python valide dans l'environnement $ENV_NAME."
        exit 1
    fi
fi

# ------------------------------------------------------------
# 2. Vérification du fichier d'application (spectroscopy_tab.py)
# ------------------------------------------------------------

# Chemin du fichier spécifique à lancer
APP_FILE="home/jpvignes/Bureau/NPOAP-Linux-Ver-1.0-main/gui_qt/spectroscopy_tab.py"
APP_FILE="/home/jpvignes/Bureau/NPOAP-Linux-Ver-1.0-main/gui_qt/spectroscopy_tab.py"

if [ ! -f "$APP_FILE" ]; then
    echo "Erreur: Le fichier d'application $APP_FILE non trouve."
    exit 1
fi

# ------------------------------------------------------------
# 3. Lancement de l'application
# ------------------------------------------------------------

echo "--- Lancement de StarExtractor (spectroscopy_tab.py) ---"

# Exécution directe du fichier avec l'interpréteur Conda
# On utilise $PY_ASTRO et on passe le chemin absolu du fichier comme argument
"$PY_ASTRO" "$APP_FILE"

# Récupération du code de sortie
EXIT_CODE=$?

if [ "$EXIT_CODE" -eq 0 ]; then
    echo ""
    echo "========================================="
    echo "================= Application lancée avec succes. =================="
    echo "========================================="
    exit 0
else
    echo ""
    echo "========================================="
    echo "================= Erreur lors du lancement ! (code $EXIT_CODE) =================="
    echo "========================================="
    
    echo "Veuillez lancer la re-installation des dépendances si nécessaire :"
    echo "   $PY_ASTRO -m pip install -e ."
    
    exit "$EXIT_CODE"
fi
