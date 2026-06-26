"""
ingest_controller.py — Ingestion domain: PDF discovery, pipeline execution.
Decoupled from UI; communicates via callbacks only. No tkinter imports.
"""
import os
import threading
from pathlib import Path


class IngestController:
    def __init__(
        self,
        lazy_import_fn,
        on_progress,       # (percent: int, message: str) -> None
        on_log,            # (message: str) -> None
        on_complete,       # () -> None
        on_error,          # (message: str) -> None
        on_file_map_reload,# () -> None
    ):
        self._lazy_import = lazy_import_fn
        self._on_progress = on_progress
        self._on_log = on_log
        self._on_complete = on_complete
        self._on_error = on_error
        self._on_file_map_reload = on_file_map_reload

    # ── Public ────────────────────────────────────────────────────────────────

    def run(self, pdf_mode: str, selected_folders: list):
        threading.Thread(
            target=self._worker,
            args=(pdf_mode, list(selected_folders)),
            daemon=True,
        ).start()

    # ── PDF collection ────────────────────────────────────────────────────────

    def _collect_pdfs_from_folders(self, folders: list) -> list:
        """Recursively walk all subfolders and collect every .pdf path."""
        seen = set()
        for folder in folders:
            if not os.path.isdir(folder):
                continue
            for p in Path(folder).rglob("*.pdf"):
                if p.is_file():
                    resolved = str(p.resolve())
                    if resolved not in seen:
                        seen.add(resolved)
        return sorted(seen)

    # ── Worker ────────────────────────────────────────────────────────────────

    def _worker(self, pdf_mode: str, selected_folders: list):
        try:
            ingest_mod, err = self._lazy_import("ingest")
            if err:
                raise ImportError(f"ingest module failed:\n{err.strip().splitlines()[-1]}")

            if pdf_mode == "scan":
                scanner_mod, err = self._lazy_import("pdf_scanner")
                if err:
                    raise ImportError(f"pdf_scanner module failed:\n{err.strip().splitlines()[-1]}")
                self._on_log("Scanning for PDFs across available drives...")
                pdf_paths = scanner_mod.scan_and_select(auto_confirm=True)
            else:
                self._on_log(f"Scanning {len(selected_folders)} folder(s) recursively (including subfolders)...")
                pdf_paths = self._collect_pdfs_from_folders(selected_folders)

            if not pdf_paths:
                raise RuntimeError("No PDFs found to ingest.")

            self._on_log(f"Found {len(pdf_paths)} PDF(s). Starting ingestion...")
            ingest_mod.ingest_files(
                pdf_paths, 300, 50,
                progress_callback=self._handle_progress,
            )
            self._on_file_map_reload()
            self._on_complete()

        except Exception as exc:
            self._on_error(str(exc))

    def _handle_progress(self, percent: int, message: str):
        self._on_progress(percent, message)
        self._on_log(message)
