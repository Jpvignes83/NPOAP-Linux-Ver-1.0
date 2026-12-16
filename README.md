# NPOAP Linux Ver 1.0

**NPOAP** (*Nouvelle Plateforme d’Observation et d’Analyse Photométrique*) — distribution **Linux** pour l’astronomie amateur et professionnelle : réduction CCD, photométrie (exoplanètes, astéroïdes, transitoires), occultations, spectroscopie, catalogues, etc.

Cette version fournit une interface **Qt** (défaut produit, `main_qt.py` / PySide6 + pyqtgraph) et un repli **Tk** (`main.py`). HOPS reste une interface Tk lancée en processus externe (tkinter requis dans l’environnement).

Dépôt : [Jpvignes83/NPOAP-Linux-Ver-1.0](https://github.com/Jpvignes83/NPOAP-Linux-Ver-1.0)

## Prérequis

- Linux (Ubuntu 20.04+ / Debian 11+ ou équivalent)
- [Miniconda](https://docs.conda.io/en/latest/miniconda.html) ou Anaconda
- Environnement conda **`astroenv`** avec **Python 3.11** (créé par l’installateur s’il n’existe pas)
- Optionnel (compilation PHOEBE) : `build-essential` (Debian/Ubuntu) ou outils de développement équivalents
- Affichage graphique (X11 / Wayland) pour la GUI

Guide détaillé : **[README_INSTALLATION.md](./README_INSTALLATION.md)**  
Manuel historique (encore centré Windows) : [`docs/MANUEL_INSTALLATION.md`](./docs/MANUEL_INSTALLATION.md)

## Installation (rapide)

```bash
git clone https://github.com/Jpvignes83/NPOAP-Linux-Ver-1.0.git
cd NPOAP-Linux-Ver-1.0
chmod +x INSTALLER_NPOAP_ASTROENV_LINUX.sh LANCER_NPOAP_ASTROENV.sh
./INSTALLER_NPOAP_ASTROENV_LINUX.sh
```

L’installateur crée/active `astroenv` (Python 3.11) et exécute `pip install -r requirements.txt` (profil autonome : cœur + optionnels PyPI, dont `PySide6>=6.6` et `pyqtgraph>=0.13`).

## Lancement

**Qt (recommandé)** — script présent dans le dépôt :

```bash
./LANCER_NPOAP_ASTROENV.sh
# équivalent :
# conda activate astroenv && python main_qt.py
```

**Tk (repli)** — le script `LANCER_NPOAP_TK_ASTROENV.sh` peut **manquer** dans le dépôt public ; en ce cas :

```bash
conda activate astroenv
python main.py
```

(Si vous disposez du script dans la Library / store Project, placez-le à la racine puis `chmod +x LANCER_NPOAP_TK_ASTROENV.sh` et lancez-le.)

## Structure sommaire

| Élément | Rôle |
|---------|------|
| `main_qt.py` | Point d’entrée GUI Qt |
| `main.py` | Point d’entrée GUI Tk (repli) |
| `gui_qt/` | Interface Qt (PySide6) |
| `gui/` | Interface Tk |
| `core/` | Pipelines et calculs |
| `external_apps/` | Applications externes (ex. HOPS modifié) |
| `requirements.txt` | Dépendances pip (profil autonome) |
| `INSTALLER_NPOAP_ASTROENV_LINUX.sh` | Installateur conda `astroenv` |
| `LANCER_NPOAP_ASTROENV.sh` | Lanceur Qt |
| `docs/` | Manuels et modes d’emploi |
| `config.py`, `tabs_enabled.json` | Configuration |

## Documentation

- [README_INSTALLATION.md](./README_INSTALLATION.md) — installation Linux pas à pas
- [`docs/MANUEL_UTILISATEUR.md`](./docs/MANUEL_UTILISATEUR.md) — utilisation
- [`docs/MANUEL_NPOAP.md`](./docs/MANUEL_NPOAP.md), [`docs/ACKNOWLEDGEMENTS.md`](./docs/ACKNOWLEDGEMENTS.md)

## Licence

Apache License 2.0 — voir [`LICENSE`](./LICENSE).
