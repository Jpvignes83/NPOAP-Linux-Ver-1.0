#!/bin/bash

# ============================================================
# Installation StarExtractor - environnement conda astroenv
# Idempotent : peut être relancé sans casse.
# Jamais de "conda" sur le PATH : python.exe hardcodé/trouvé.
# ============================================================

echo "--- Installation StarExtractor (astroenv) ---"
echo "Dossier actuel : $(pwd)"

# ------------------------------------------------------------
# 1. Définition de la variable PYTHONNOUSERSITE (équivalent Windows set)
PYTHONNOUSERSITE=1


# ------------------------------------------------------------

# ------------------------------------------------------------
# 2. Définition de la variable PYTHONNOUSERSITE (équivalent Windows set)
PYTHONNOUSERSITE=1

# ------------------------------------------------------------
# 2. Recherche de l'exécutable Python (Méthode la plus directe)
PY_ASTRO=""

# Chemin principal attendu pour Miniconda
CONDA_ROOT="$HOME/miniconda3"
ENV_NAME="astroenv"

# Chercher le chemin exact du Python à l'intérieur de l'environnement astroenv
PYTHON_PATH="${CONDA_ROOT}/envs/${ENV_NAME}/bin/python"

if [ -f "$PYTHON_PATH" ]; then
    PY_ASTRO="$PYTHON_PATH"
    echo "Python trouvé via chemin direct : $PY_ASTRO"
else
    # Si le chemin direct échoue, essayer de relancer avec conda run
    PY_ASTRO=$(conda run python 2>/dev/null)
    if [ -n "$PY_ASTRO" ]; then
        echo "Python trouvé via 'conda run' : $PY_ASTRO"
    else
        echo "ERREUR: Impossible de trouver un exécutable Python valide dans l'environnement $ENV_NAME."
        echo "Veuillez vérifier que conda est correctement initialisé dans votre shell."
        read -p "Appuyez sur Entrée pour quitter..."
        exit 1
    fi
fi
echo ""
# 3. Vérification du fichier pyproject.toml
if [ ! -f "pyproject.toml" ]; then
    echo "ERREUR: pyproject.toml introuvable dans $(pwd)"
    echo "Placez ce script à la racine du dépôt StarExtractor."
    read -p "Appuyez sur Entrée pour quitter..."
    exit 1
fi

echo "[1/4] Mise à jour de pip..."
"$PY_ASTRO" -m pip install --upgrade pip
if [ $? -ne 0 ]; then
    echo "ERREUR: Échec de la mise à jour de pip."
    read -p "Appuyez sur Entrée pour quitter..."
    exit 1
fi
echo ""

echo "[2/4] Installation editable du package..."
"$PY_ASTRO" -m pip install -e .
if [ $? -ne 0 ]; then
    echo "ERREUR: Échec de l'installation editable."
    read -p "Appuyez sur Entrée pour quitter..."
    exit 1
fi
echo ""

echo "[3/4] Vérification / installation de PySide6 dans astroenv (via Conda)..."

# Tentative de vérifier si PySide6 est déjà installé dans l'environnement Conda
conda list | grep pyside6

if ! conda list | grep -q pyside6; then
    echo "PySide6 non trouvé dans Conda. Installation via Conda..."
    # Utilisation de conda pour installer PySide6, ce qui gère mieux les dépendances
    conda install -n astroenv pyside6 -y
else
    echo "PySide6 trouvé dans Conda. Reinstallation forcée via Conda pour garantir..."
    # Si déjà installé par conda, on peut forcer la mise à jour ou la réinstallation via conda
    conda install -n astroenv pyside6 -y
fi

echo "Vérification finale : PySide6 OK."
echo "[4/4] Contrôle final des imports..."
"$PY_ASTRO" -c "import starextractor, PySide6, numpy, scipy, astropy, pyqtgraph; print('OK: starextractor + dépendances')"
if [ $? -ne 0 ]; then
    echo "ERREUR: Imports incomplets après installation."
    read -p "Appuyez sur Entrée pour quitter..."
    exit 1
fi
echo ""

echo "========================================="
echo "Installation terminée avec succès."
echo ""
echo "Pour lancer l'application, utilisez :"
echo "   ./Start_StarExtractor.sh"
echo ""
echo "(Ne lancez pas via un autre Python / usersite.)"
echo "========================================="

# Pause pour garder la fenêtre ouverte
read -p "Appuyez sur Entrée pour fermer..."
exit 0
