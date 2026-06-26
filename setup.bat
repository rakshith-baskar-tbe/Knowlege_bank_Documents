@echo off
setlocal enabledelayedexpansion

echo ============================================
echo  PDF Knowledge Bank - Setup (CUDA 12.8)
echo ============================================

:: ── Step 0: Find Python 3.12 ─────────────────────────────────────────────────
echo.
echo [0/5] Locating Python 3.12...

set PYTHON312=
for %%P in (
    "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
    "%ProgramFiles%\Python312\python.exe"
    "%ProgramFiles(x86)%\Python312\python.exe"
    "C:\Python312\python.exe"
) do (
    if exist %%P (
        set PYTHON312=%%~P
    )
)

if "!PYTHON312!"=="" (
    echo Python 3.12 not found. Installing via winget...
    winget install --id Python.Python.3.12 --source winget --silent --accept-package-agreements --accept-source-agreements

    for %%P in (
        "%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
        "%ProgramFiles%\Python312\python.exe"
        "%ProgramFiles(x86)%\Python312\python.exe"
        "C:\Python312\python.exe"
    ) do (
        if exist %%P (
            set PYTHON312=%%~P
        )
    )
)

if "!PYTHON312!"=="" (
    echo [ERROR] Python 3.12 not found after install. Please install from https://www.python.org/downloads/ and re-run.
    pause
    exit /b 1
)

echo Found: !PYTHON312!
"!PYTHON312!" --version

:: ── Step 1: Create .venv with Python 3.12 ────────────────────────────────────
echo.
echo [1/5] Creating virtual environment (.venv)...
if not exist ".venv" (
    "!PYTHON312!" -m venv .venv
    echo .venv created.
) else (
    echo .venv already exists, skipping creation.
)

set PY=.venv\Scripts\python.exe
set PIP=%PY% -m pip

:: ── Step 2: Upgrade pip tooling ───────────────────────────────────────────────
echo.
echo [2/5] Upgrading pip tooling...
%PIP% install --upgrade pip setuptools wheel

:: ── Step 3: PyTorch CUDA 12.8 ─────────────────────────────────────────────────
echo.
echo [3/5] Installing PyTorch (CUDA 12.8 - Blackwell compatible)...
%PIP% install torch torchvision --index-url https://download.pytorch.org/whl/cu128

:: ── Step 4: llama-cpp-python CUDA 12.8 wheel ─────────────────────────────────
echo.
echo [4/5] Installing llama-cpp-python (CUDA 12.5 wheel - compatible with PyTorch cudart64_12.dll)...
%PIP% install --upgrade --force-reinstall --no-cache-dir ^
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu125 ^
  --only-binary=llama-cpp-python ^
  llama-cpp-python

:: ── Step 5: Remaining dependencies ───────────────────────────────────────────
echo.
echo [5/5] Installing remaining dependencies...
%PIP% install "numpy<2" sentence-transformers tqdm==4.66.2 colorama==0.4.6 pandas scikit-learn
%PIP% install pymupdf4llm rank_bm25 easyocr

echo.
echo Installing FAISS (CPU - faiss-gpu has no Windows PyPI wheels)...
%PIP% install faiss-cpu

:: ── Verification ──────────────────────────────────────────────────────────────
echo.
echo ============================================
echo  Verifying installs...
echo ============================================
%PY% -c "import torch; print('Torch CUDA:', torch.cuda.is_available()); print('Device:', torch.cuda.get_device_name(0) if torch.cuda.is_available() else 'CPU'); cap=torch.cuda.get_device_capability(); print('Compute capability:', cap); print('BF16 supported:', cap[0]>=8)"
%PY% -c "import llama_cpp; print('llama-cpp-python import OK')"
%PY% -c "import faiss; print('FAISS version:', faiss.__version__)"
%PY% -c "import pymupdf4llm; print('pymupdf4llm import OK')"
%PY% -c "import rank_bm25; print('rank_bm25 import OK')"

echo.
echo ============================================
echo  Setup complete!
echo  Activate venv:  .venv\Scripts\activate
echo  Run the app:    python gui_app.py
echo  Run CLI:        python main.py --pdf_folder .\pdf_folder
echo ============================================
pause
