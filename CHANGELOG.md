# Changelog

All notable changes to this project will be documented in this file.

## [0.3.0] - 2026-06-26

### Added
- **Hybrid retrieval**: BM25 keyword search + FAISS dense search fused via Reciprocal Rank Fusion.
- **Cross-encoder reranker**: `cross-encoder/ms-marco-MiniLM-L-6-v2` precision pass over top-15 candidates.
- **OCR support**: EasyOCR (GPU-accelerated, no system Tesseract) auto-triggers for scanned / image-only PDF pages.
- **Incremental ingestion**: re-ingest skips already-indexed files; new files are merged into the existing FAISS index. BM25 index rebuilt in full for consistency.
- **Recursive subfolder scanning**: ingestion now walks all subfolders via `Path.rglob("*.pdf")`.
- **PDFChatApp refactor**: split into `IngestController` + `QueryController` (callback-based, no tkinter); `PDFChatApp` reduced to thin UI orchestrator.

### Changed
- PDF extraction: `pdfplumber` → `pymupdf4llm` (~40× faster; cleaner LLM-ready markdown output). Image placeholder markers stripped before indexing.
- Embedding model: `all-MiniLM-L6-v2` (384-dim) → `BAAI/bge-base-en-v1.5` (768-dim, +27% MTEB retrieval recall). Old index incompatible; re-ingest required.
- LLM: Mistral-7B-Instruct-v0.2-Q4_K_M → `Meta-Llama-3.1-8B-Instruct-Q4_K_M` (bartowski); better instruction following for RAG grounding.
- Prompt template updated from Mistral `[INST]` format to Llama 3.1 `<|start_header_id|>` format.
- GPU: BF16 embeddings + TF32 matmul (`torch.set_float32_matmul_precision("high")`) enabled for Blackwell sm_120.
- `n_ctx` 8192 (safe for 8 GB VRAM with Llama Q4_K_M), `n_batch` 512.
- Embedding batch size 64 → 128; chunks sorted by length before GPU batching (+48% throughput).
- `setup.bat` now installs `pymupdf4llm`, `rank_bm25`, `easyocr`; removes `pdfplumber`.
- Relevance scores in formatter now apply sigmoid to cross-encoder logits (was showing raw logit × 100 as %).
- FAISS GPU transfer removed (no Windows PyPI wheels for faiss-gpu; FAISS search is <100 ms, not the bottleneck).

### Fixed
- Empty "Error:" message on dimension-mismatch queries: now raises descriptive `RuntimeError` with instructions.
- Model tag file (`embed_model.txt`) saved alongside index to detect stale indexes from model upgrades.

## [0.2.2] - 2026-03-28

### Added
- Lightweight release packaging script for GitHub-friendly distribution.

### Changed
- Public release packaging no longer bundles the local `index_store`, reducing package size and avoiding shipping personal document-derived embeddings.
- Release notes and README now describe the lighter release path and GitHub asset-size limitations more clearly.

## [0.2.1] - 2026-03-26

### Added
- Conda-based GitHub Actions workflow for basic linting, compile checks, and smoke tests.
- Shared `app_paths.py` helper to resolve runtime paths correctly in source and frozen builds.

### Changed
- Dependency setup now pins `numpy<2` anywhere `faiss-cpu` is installed to avoid binary compatibility issues.
- Release builds now read runtime assets such as `VERSION`, `models`, and `index_store` from the packaged app folder.
- Windows release zipping now uses `tar.exe` instead of `Compress-Archive` for large packaged builds.

### Fixed
- Packaged EXE now uses the correct frozen-app paths instead of falling back to source-layout paths.
- Query/import failures caused by `faiss-cpu` loading against NumPy 2.x are resolved.
- Packaged app version display now reflects the bundled `VERSION` file correctly.

## [0.2.0] - 2026-03-26

### Added
- Multi-folder selection in the GUI for targeted ingestion.
- Structured GUI answers with summary, source index, and highlights.
- First-launch in-app onboarding panel with `Don't show again`, `Close`, and `Start Ingestion`.
- Startup splash/loading screen in the GUI.
- Release build script for Windows packaging.
- Repository hygiene via `.gitignore`.

### Changed
- Packaging configuration now bundles lazy-imported modules and required runtime assets more reliably.
- Release builds now copy existing `models`, `index_store`, and `pdf_folder` into the packaged app folder.
- Scan mode filters out more noisy software/package directories.
- Unreadable PDFs are summarized during ingest instead of flooding the log with warnings.
- Model handling is more resilient, with automatic download support when the model is missing.

### Fixed
- GUI PDF links now open the correct file instead of reusing a shared binding.
- Duplicate PDF basenames are handled more safely in the GUI.
- Relative path handling is more robust across CLI and GUI entry points.
- Query `top_k` handling is safer for small indexes.

## [0.1.0] - 2026-03-25

### Added
- Initial local PDF RAG workflow with PDF extraction, embedding, FAISS retrieval, CLI querying, and Tkinter GUI.
