# Guide d’installation NPOAP — Linux

Distribution : **NPOAP-Linux-Ver-1.0**  
Dépôt : https://github.com/Jpvignes83/NPOAP-Linux-Ver-1.0  

Ce guide remplace, pour Linux, les étapes `.bat` du manuel historique [`docs/MANUEL_INSTALLATION.md`](./docs/MANUEL_INSTALLATION.md).

## 1. Prérequis

| Élément | Détail |
|---------|--------|
| OS | Ubuntu 20.04+, Debian 11+, Fedora, ou équivalent |
| Conda | [Miniconda](https://docs.conda.io/en/latest/miniconda.html) ou Anaconda |
| Python cible | **3.11** dans l’environnement conda nommé **`astroenv`** |
| Affichage | Session graphique (GUI Qt / Tk) |
| Git | Optionnel (clone du dépôt ; certains paquets optionnels hors profil autonome) |

### Dépendances système recommandées

**Debian / Ubuntu :**

```bash
sudo apt-get update
sudo apt-get install -y python3-tk python3-dev build-essential
```

- `python3-tk` : utile si tkinter système est requis ; le Python **conda** d’`astroenv` embarque en général Tcl/Tk — à vérifier après install.
- `build-essential` : souvent nécessaire pour compiler **PHOEBE** (`phoebe` dans `requirements.txt`).

**Fedora :**

```bash
sudo dnf install python3-tkinter python3-devel gcc gcc-c++
# ou : sudo dnf groupinstall "Development Tools"
```

## 2. Installer Miniconda (si besoin)

Suivre la documentation officielle Miniconda (installeur Linux), puis rouvrir le terminal et vérifier :

```bash
conda --version
```

Chemins typiques recherchés par l’installateur NPOAP : `~/miniconda3`, `~/anaconda3`, `~/miniforge3`, `~/mambaforge`, `/opt/conda`, etc.

## 3. Cloner et lancer l’installateur

```bash
git clone https://github.com/Jpvignes83/NPOAP-Linux-Ver-1.0.git
cd NPOAP-Linux-Ver-1.0
chmod +x INSTALLER_NPOAP_ASTROENV_LINUX.sh LANCER_NPOAP_ASTROENV.sh
./INSTALLER_NPOAP_ASTROENV_LINUX.sh
```

### Ce que fait `INSTALLER_NPOAP_ASTROENV_LINUX.sh`

1. Vérifie la présence de `requirements.txt` à la racine.
2. Localise `conda` et la base conda.
3. Crée l’environnement **`astroenv`** avec `python=3.11` s’il n’existe pas (`conda create -n astroenv python=3.11 -y`).
4. Active `astroenv`, met à jour pip.
5. Exécute : `python -m pip install --no-warn-script-location -r requirements.txt`
6. Vérifie rapidement les imports **PySide6**, **pyqtgraph** et **tkinter**.

Le fichier `requirements.txt` de cette distribution est un **profil autonome** (cœur + optionnels PyPI). Il inclut notamment :

```text
PySide6>=6.6
pyqtgraph>=0.13
```

ainsi que des paquets scientifiques (numpy, astropy, photutils, phoebe, etc.). Voir le fichier pour la liste complète.

**Mode non interactif** (scripts / CI) :

```bash
NPOAP_INSTALLER_NESTED=1 ./INSTALLER_NPOAP_ASTROENV_LINUX.sh
```

## 4. Vérifications après installation

```bash
conda activate astroenv
python -c "import PySide6, pyqtgraph; print('OK: PySide6 + pyqtgraph')"
python -c "import tkinter; print('OK: tkinter (HOPS)')"
python --version   # attendre 3.11.x
```

Si PySide6 / pyqtgraph manquent :

```bash
conda activate astroenv
python -m pip install --no-warn-script-location "PySide6>=6.6" "pyqtgraph>=0.13"
```

Si tkinter manque (HOPS / repli Tk) :

```bash
# Debian/Ubuntu — souvent suffisant côté système ; sinon recréer astroenv
# avec le Python conda officiel (Tcl/Tk inclus) :
conda activate astroenv
# ou :
sudo apt-get install -y python3-tk
```

L’installateur NPOAP rappelle aussi : en cas d’échec d’import tkinter, réinstaller `astroenv` avec le Python conda officiel.

## 5. Lancement

### GUI Qt (défaut produit)

Le script **`LANCER_NPOAP_ASTROENV.sh`** est **présent** dans le dépôt public :

```bash
cd /chemin/vers/NPOAP-Linux-Ver-1.0
./LANCER_NPOAP_ASTROENV.sh
```

Équivalent manuel :

```bash
conda activate astroenv
python main_qt.py
```

### GUI Tk (repli)

Le script **`LANCER_NPOAP_TK_ASTROENV.sh`** peut **manquer** dans le dépôt public. Contournement :

```bash
conda activate astroenv
python main.py
```

S’il est disponible dans la **Library** / store Project du chantier NPOAP, copiez-le à la racine de la distribution :

```bash
chmod +x LANCER_NPOAP_TK_ASTROENV.sh
./LANCER_NPOAP_TK_ASTROENV.sh
```

HOPS exige **tkinter** dans `astroenv` (processus externe depuis le panneau Qt ou via l’UI Tk).

## 6. Dépannage courant

### `conda` introuvable

Installer Miniconda, puis rouvrir le terminal (ou `source ~/miniconda3/etc/profile.d/conda.sh`).

### Échec pip / PHOEBE

PHOEBE nécessite souvent un compilateur C++ :

```bash
sudo apt-get install -y build-essential   # Debian/Ubuntu
# puis relancer :
./INSTALLER_NPOAP_ASTROENV_LINUX.sh
```

### `ModuleNotFoundError: No module named 'PySide6'` / `pyqtgraph`

Relancer l’installateur, ou pip manuel (section 4). Ne pas installer Qt via conda pour la GUI NPOAP : le flux prévu est **pip-only** (PySide6 + pyqtgraph).

### `ModuleNotFoundError: No module named 'tkinter'`

Voir section 4. Sous Linux, le message d’erreur classique du manuel historique suggère `python3-tk` ; avec conda, préférer un env `astroenv` créé avec le Python Miniconda standard.

### Python d’`astroenv` &lt; 3.11

```bash
conda activate astroenv
conda install "python>=3.11" -y
# ou recréer :
# conda remove -n astroenv --all -y
# conda create -n astroenv python=3.11 -y
# puis relancer l’installateur
```

### Scripts `.sh` dans `scripts/` qui échouent bizarrement

Certains scripts sous `scripts/` (WSL / KBMOD) sont en **CRLF**. Pour un usage bash natif Linux :

```bash
sed -i 's/\r$//' scripts/*.sh
```

### Fonctionnalités hors profil autonome

Exclus volontairement du `requirements.txt` autonome (install séparée) : ezpadova (git+), Prospector/FSPS, kbmod, CuPy, catalogues astrometry-data-*. Voir commentaires en tête de `requirements.txt` et `docs/MANUEL_INSTALLATION.md`.

Le dialogue KBMOD de la GUI Qt est conçu pour un lancement via **`wsl`** (parcours Windows → WSL) ; sous Linux natif, ce flux n’est pas le chemin d’installation principal de NPOAP.

## 7. Fichiers utiles à la racine

| Fichier | Présence repo public | Rôle |
|---------|----------------------|------|
| `INSTALLER_NPOAP_ASTROENV_LINUX.sh` | Oui | Install conda `astroenv` + pip |
| `LANCER_NPOAP_ASTROENV.sh` | Oui | Lance `main_qt.py` |
| `LANCER_NPOAP_TK_ASTROENV.sh` | Peut manquer | Lance `main.py` (sinon : `python main.py`) |
| `requirements.txt` | Oui | Dépendances pip |
| `main_qt.py` / `main.py` | Oui | Entrées GUI |

## 8. Suite

- Utilisation : [`docs/MANUEL_UTILISATEUR.md`](./docs/MANUEL_UTILISATEUR.md)
- Remerciements / stack : [`docs/ACKNOWLEDGEMENTS.md`](./docs/ACKNOWLEDGEMENTS.md)
- Licence : [`LICENSE`](./LICENSE) (Apache-2.0)
