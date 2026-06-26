@echo off
setlocal
set /p APP_VERSION=<VERSION

echo ============================================
echo  PDF Knowledge Bank - Release Build v%APP_VERSION%
echo ============================================

where pyinstaller >nul 2>nul
if errorlevel 1 (
  echo [ERROR] PyInstaller is not installed in this environment.
  echo Run: python -m pip install pyinstaller
  exit /b 1
)

if not exist build mkdir build
if not exist dist mkdir dist

if not exist models\mistral-7b-instruct-v0.2.Q4_K_M.gguf (
  echo [ERROR] Standalone release requires the local model file.
  echo Expected: models\mistral-7b-instruct-v0.2.Q4_K_M.gguf
  echo Download it first, then rerun this script.
  exit /b 1
)

echo.
echo [1/5] Cleaning previous build output...
if exist build\PDF_Knowledge_Bank rmdir /s /q build\PDF_Knowledge_Bank
if exist dist\PDF_Knowledge_Bank rmdir /s /q dist\PDF_Knowledge_Bank
if exist dist\PDF_Knowledge_Bank-v%APP_VERSION%.zip del /q dist\PDF_Knowledge_Bank-v%APP_VERSION%.zip

echo.
echo [2/5] Building application bundle...
pyinstaller --noconfirm --clean PDF_Knowledge_Bank.spec
if errorlevel 1 exit /b 1

echo.
echo [3/5] Preparing release folders...
if not exist dist\PDF_Knowledge_Bank\pdf_folder mkdir dist\PDF_Knowledge_Bank\pdf_folder
if not exist dist\PDF_Knowledge_Bank\index_store mkdir dist\PDF_Knowledge_Bank\index_store
if not exist dist\PDF_Knowledge_Bank\models mkdir dist\PDF_Knowledge_Bank\models

copy /y README.md dist\PDF_Knowledge_Bank\README.md >nul
copy /y app_config.json dist\PDF_Knowledge_Bank\app_config.json >nul
copy /y setup.bat dist\PDF_Knowledge_Bank\setup.bat >nul
copy /y VERSION dist\PDF_Knowledge_Bank\VERSION >nul
copy /y CHANGELOG.md dist\PDF_Knowledge_Bank\CHANGELOG.md >nul
if exist RELEASE_NOTES_%APP_VERSION%.md copy /y RELEASE_NOTES_%APP_VERSION%.md dist\PDF_Knowledge_Bank\RELEASE_NOTES_%APP_VERSION%.md >nul
if exist models\* xcopy /e /i /y models dist\PDF_Knowledge_Bank\models >nul
if exist pdf_folder\* xcopy /e /i /y pdf_folder dist\PDF_Knowledge_Bank\pdf_folder >nul

echo This release does not bundle a local FAISS index.> dist\PDF_Knowledge_Bank\index_store\README.txt
echo Re-ingest your own PDFs after launch to build a fresh local index.>> dist\PDF_Knowledge_Bank\index_store\README.txt

echo.
echo [4/5] Creating zip artifact...
tar.exe -a -c -f "dist\PDF_Knowledge_Bank-v%APP_VERSION%.zip" -C "dist" "PDF_Knowledge_Bank"
if errorlevel 1 exit /b 1

echo.
echo [5/5] Release bundle ready:
echo   dist\PDF_Knowledge_Bank\
echo   dist\PDF_Knowledge_Bank-v%APP_VERSION%.zip
echo.
echo Ship this folder with:
echo   - PDF_Knowledge_Bank.exe
echo   - bundled Python runtime and app dependencies
echo   - models\  (required and bundled for offline use)
echo   - pdf_folder\  (drop PDFs here, or use GUI folder list)
echo   - empty index_store\  (created for first-run ingestion only)
echo   - VERSION, CHANGELOG.md, and release notes

endlocal
