---
cursor:
  subagentId: "bc-f4b75347-26e6-5904-855f-489e9b7a737c"
---

# NPOAP Linux Ver 1.0 — vérification de complétude

**Repo inspecté** : `https://github.com/Jpvignes83/NPOAP-Linux-Ver-1.0` (branche `main`, commit `6faf7f753a91c48ac7dc24bb7ff9d6f034bb633e`)  
**Date** : 2026-12-16 (Europe/Paris)

## Verdict

**Incomplet pour une installation Linux « clé en main »** : le cœur applicatif et l’installateur `.sh` sont présents, mais les **deux lanceurs Linux manquent dans le dépôt public**. Scripts de secours livrés dans le store Project (voir ci-dessous).

## Checklist

| Élément | Statut dans le clone | Notes |
|--------|----------------------|-------|
| `requirements.txt` | Présent | Profil autonome (cœur + optionnels PyPI) |
| `main_qt.py` | Présent | Entrée Qt (défaut produit) |
| `main.py` | Présent | Repli Tk |
| `gui_qt/` + `gui/` | Présents | Qt + Tk |
| Installateur Linux `.sh` | Présent | `INSTALLER_NPOAP_ASTROENV_LINUX.sh` (LF, shebang OK) |
| Lanceur Qt Linux | **Manquant** dans le repo | Attendu : `LANCER_NPOAP_ASTROENV.sh` |
| Lanceur Tk Linux | **Manquant** dans le repo | Attendu : `LANCER_NPOAP_TK_ASTROENV.sh` |
| README / doc install | Partiel | `README.md` minimal ; `docs/MANUEL_INSTALLATION.md` riche mais centré Windows (`.bat`) |
| PySide6 / pyqtgraph | Dans `requirements.txt` | `PySide6>=6.6`, `pyqtgraph>=0.13` |
| tkinter / HOPS | Implicite | HOPS via `external_apps/hopsmodified.zip` + `gui_qt/hops_panel.py` ; tkinter = Python conda / paquet système |
| `.bat` Windows sans équivalent Linux | Oui (doc + code) | Docs citent `LANCER_NPOAP_ASTROENV.bat`, `LANCER_NPOAP_TK_ASTROENV.bat`, `installation.bat`, `LANCEMENT.bat` — absents du clone (normal pour une distro Linux) ; **équivalents `.sh` lanceurs absents** |
| Chemins Windows hardcodés | Présents (non bloquants install) | Ex. `gui_qt/star_extractor_panel.py` (`C:\Program Files\…`), `utils/create_gaia_index.py`, `core/fast_astrometry.py` (CUDA Windows) ; `config.py` : `KBMOD_WSL_PYTHON=/home/docke/...` (chemin utilisateur) |
| CRLF / shebangs | Mixte | Installateur racine : LF OK. Scripts `scripts/*.sh` (WSL/KBMOD) : **CRLF** — risque d’échec sous bash Linux natif |
| `.ps1` Windows à la racine | Présents | `installation_miniconda_download.ps1`, `normalize_requirements_utf8.ps1` — pas d’équivalent Linux (non bloquant si Miniconda déjà installé) |

## Manques bloquants (install / lancement Linux)

1. **`LANCER_NPOAP_ASTROENV.sh`** absent du dépôt public  
2. **`LANCER_NPOAP_TK_ASTROENV.sh`** absent du dépôt public  

Sans eux : installation possible via l’installateur + `python main_qt.py` / `python main.py` après `conda activate astroenv`, mais pas de double-clic / script one-shot fourni dans le repo.

### Manques non bloquants (qualité / doc)

- README quasi vide (`# NPOAP-Linux-Ver-1.0` + une ligne).  
- Manuel d’install encore orienté `.bat` / Windows.  
- `lightkurve` cité dans les commentaires / manuel pour ExTTV TESS, **absent** de `requirements.txt` et `requirements_install_optionnels.txt` (commentaire optionnels dit « dans le profil principal » — faux pour ce clone).  
- CRLF sur `scripts/bootstrap_npoap_wsl_very_lite.sh`, `scripts/ensure_wsl_astroenv_py311.sh`, `scripts/install_kbmod_wsl.sh`.  
- Nombreux `.py` en CRLF (Python tolère ; pas bloquant).

## Fichiers livrés / mis à jour (store Project)

| Fichier | Rôle |
|---------|------|
| `/cursor/stores/bc-f7a1c28d-ca06-49b9-a3d9-6068e4bd53aa/docs/INSTALLER_NPOAP_ASTROENV_LINUX.sh` | Identique au clone (resync) |
| `/cursor/stores/bc-f7a1c28d-ca06-49b9-a3d9-6068e4bd53aa/docs/LANCER_NPOAP_ASTROENV.sh` | Lanceur Qt → `main_qt.py` / conda `astroenv` |
| `/cursor/stores/bc-f7a1c28d-ca06-49b9-a3d9-6068e4bd53aa/docs/LANCER_NPOAP_TK_ASTROENV.sh` | Lanceur Tk → `main.py` / conda `astroenv` |
| `/cursor/stores/bc-f7a1c28d-ca06-49b9-a3d9-6068e4bd53aa/docs/npoap-linux-verif-completude.md` | Ce rapport |

**À copier à la racine du clone** (à côté de `main_qt.py`) pour compléter la distro locale :

```bash
cp docs/INSTALLER_NPOAP_ASTROENV_LINUX.sh docs/LANCER_NPOAP_ASTROENV.sh docs/LANCER_NPOAP_TK_ASTROENV.sh /chemin/vers/NPOAP-Linux-Ver-1.0/
chmod +x /chemin/vers/NPOAP-Linux-Ver-1.0/*.sh
```

(Les chemins `docs/` ci-dessus sont ceux du **store Project**, pas le dossier `docs/` du dépôt.)

## Commandes exactes — installer et lancer

Prérequis : Miniconda/Anaconda (Python 3.11 pour `astroenv`). Optionnel PHOEBE : `sudo apt install build-essential` (Debian/Ubuntu).

```bash
git clone https://github.com/Jpvignes83/NPOAP-Linux-Ver-1.0.git
cd NPOAP-Linux-Ver-1.0

# Copier les lanceurs depuis le store Project (manquants dans le repo), puis :
chmod +x INSTALLER_NPOAP_ASTROENV_LINUX.sh LANCER_NPOAP_ASTROENV.sh LANCER_NPOAP_TK_ASTROENV.sh

./INSTALLER_NPOAP_ASTROENV_LINUX.sh
```

Lancement Qt (recommandé) :

```bash
./LANCER_NPOAP_ASTROENV.sh
# équivalent manuel :
# conda activate astroenv && python main_qt.py
```

Repli Tk (HOPS / tkinter) :

```bash
./LANCER_NPOAP_TK_ASTROENV.sh
# équivalent manuel :
# conda activate astroenv && python main.py
```

Si `import tkinter` échoue : `sudo apt install python3-tk` ou recréer `astroenv` avec le Python conda officiel (tk inclus).

## Recommandations amont (hors droits push Cursor)

1. Ajouter les deux lanceurs `.sh` à la racine du dépôt public.  
2. Convertir `scripts/*.sh` en LF.  
3. Enrichir `README.md` avec les commandes ci-dessus.  
4. Clarifier / ajouter `lightkurve` si ExTTV TESS fait partie du profil autonome.  
5. Remplacer ou documenter `KBMOD_WSL_PYTHON` hardcodé (`/home/docke/...`).
