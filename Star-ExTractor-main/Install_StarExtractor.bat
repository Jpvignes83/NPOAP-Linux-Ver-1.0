@echo off
setlocal EnableExtensions
chcp 65001 >nul
REM ============================================================
REM Installation StarExtractor - environnement conda astroenv
REM Idempotent : peut être relancé sans casse.
REM Jamais de "conda" sur le PATH : python.exe hardcodé/trouvé.
REM ============================================================

title Installation StarExtractor

cd /d "%~dp0"

echo.
echo ========================================
echo  Installation StarExtractor (astroenv)
echo ========================================
echo.
echo Dossier : %CD%
echo.

set "PYTHONNOUSERSITE=1"
set "PIP_USER="

set "PY_ASTRO="
if exist "%ProgramData%\Miniconda3\envs\astroenv\python.exe" set "PY_ASTRO=%ProgramData%\Miniconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%USERPROFILE%\Miniconda3\envs\astroenv\python.exe" set "PY_ASTRO=%USERPROFILE%\Miniconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%USERPROFILE%\miniconda3\envs\astroenv\python.exe" set "PY_ASTRO=%USERPROFILE%\miniconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%LOCALAPPDATA%\miniconda3\envs\astroenv\python.exe" set "PY_ASTRO=%LOCALAPPDATA%\miniconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%LOCALAPPDATA%\Miniconda3\envs\astroenv\python.exe" set "PY_ASTRO=%LOCALAPPDATA%\Miniconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%LOCALAPPDATA%\anaconda3\envs\astroenv\python.exe" set "PY_ASTRO=%LOCALAPPDATA%\anaconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%LOCALAPPDATA%\Anaconda3\envs\astroenv\python.exe" set "PY_ASTRO=%LOCALAPPDATA%\Anaconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%ProgramData%\Anaconda3\envs\astroenv\python.exe" set "PY_ASTRO=%ProgramData%\Anaconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%USERPROFILE%\Anaconda3\envs\astroenv\python.exe" set "PY_ASTRO=%USERPROFILE%\Anaconda3\envs\astroenv\python.exe"
if not defined PY_ASTRO if exist "%USERPROFILE%\anaconda3\envs\astroenv\python.exe" set "PY_ASTRO=%USERPROFILE%\anaconda3\envs\astroenv\python.exe"

if not defined PY_ASTRO (
    echo ERREUR: python astroenv introuvable.
    echo.
    echo Attendu typiquement :
    echo   C:\ProgramData\Miniconda3\envs\astroenv\python.exe
    echo.
    echo Creez l'environnement Miniconda puis relancez ce script :
    echo   conda create -n astroenv python=3.11 -y
    echo.
    pause
    exit /b 1
)

echo Python : %PY_ASTRO%
echo.

if not exist "pyproject.toml" (
    echo ERREUR: pyproject.toml introuvable dans %CD%
    echo Placez ce script a la racine du depot StarExtractor.
    pause
    exit /b 1
)

echo [1/4] Mise a jour de pip...
"%PY_ASTRO%" -m pip install --upgrade pip
if errorlevel 1 (
    echo ERREUR: echec de la mise a jour de pip.
    pause
    exit /b 1
)
echo.

echo [2/4] Installation editable du package ^(python -m pip install -e .^)...
"%PY_ASTRO%" -m pip install -e .
if errorlevel 1 (
    echo ERREUR: echec de l'installation editable.
    pause
    exit /b 1
)
echo.

echo [3/4] Verification / reinstallation de PySide6 dans astroenv...
"%PY_ASTRO%" -c "import PySide6; print('PySide6 OK:', PySide6.__file__)" 2>nul
if errorlevel 1 (
    echo PySide6 absent ou inutilisable — installation forcee dans astroenv...
    "%PY_ASTRO%" -m pip install --force-reinstall PySide6
    if errorlevel 1 (
        echo ERREUR: echec de l'installation de PySide6.
        pause
        exit /b 1
    )
) else (
    echo PySide6 deja present — reinstallation forcee pour garantir astroenv ^(pas usersite^)...
    "%PY_ASTRO%" -m pip install --force-reinstall PySide6
    if errorlevel 1 (
        echo ERREUR: echec de la reinstallation de PySide6.
        pause
        exit /b 1
    )
)
echo.

echo [4/4] Controle final des imports...
"%PY_ASTRO%" -c "import starextractor, PySide6, numpy, scipy, astropy, pyqtgraph; print('OK: starextractor + dependances')"
if errorlevel 1 (
    echo ERREUR: imports incomplets apres installation.
    pause
    exit /b 1
)
echo.

echo ========================================
echo  Installation terminee avec succes.
echo ========================================
echo.
echo Pour lancer l'application, utilisez :
echo   Start_StarExtractor.bat
echo.
echo ^(Ne lancez pas via un autre Python / usersite.^)
echo.
pause
exit /b 0
