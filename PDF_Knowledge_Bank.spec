# -*- mode: python ; coding: utf-8 -*-

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)


hiddenimports = [
    "download_model",
    "formatter",
    "ingest",
    "llm",
    "pdf_scanner",
    "query",
    "llama_cpp",
    "faiss",
]
hiddenimports += collect_submodules("sentence_transformers")
hiddenimports += collect_submodules("transformers")

binaries = []
binaries += collect_dynamic_libs("faiss")
binaries += collect_dynamic_libs("llama_cpp")

datas = [
    ("app_config.json", "."),
    ("README.md", "."),
    ("setup.bat", "."),
    ("setup.sh", "."),
]
datas += collect_data_files("sentence_transformers")
datas += copy_metadata("sentence-transformers")
datas += copy_metadata("transformers")


a = Analysis(
    ["gui_app.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="PDF_Knowledge_Bank",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="PDF_Knowledge_Bank",
)
