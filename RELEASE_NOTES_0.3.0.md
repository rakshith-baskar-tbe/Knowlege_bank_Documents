# PDF Knowledge Bank v0.3.0 — Release Notes

## What's new

### Retrieval quality
- **Hybrid search**: BM25 keyword + FAISS dense retrieval fused with Reciprocal Rank Fusion. Fault codes, part numbers, and exact terms that dense search misses are now caught by BM25.
- **Cross-encoder reranker**: top-15 candidates are re-scored with `cross-encoder/ms-marco-MiniLM-L-6-v2` before passing to the LLM. Precision significantly improved over cosine similarity alone.
- **BGE embeddings**: `BAAI/bge-base-en-v1.5` (768-dim) replaces `all-MiniLM-L6-v2` (384-dim). +27% MTEB retrieval recall.

### Ingestion speed
- **pymupdf4llm** replaces pdfplumber (~40× faster extraction).
- **OCR fallback**: scanned / image-only PDF pages are automatically OCR'd via EasyOCR (GPU-accelerated, no system Tesseract required).
- **Incremental ingest**: re-runs only process new files; existing vectors are preserved and merged.
- **Parallel extraction**: up to 8 threads (matches Core Ultra 9 285H core count).
- Chunks sorted by length before GPU batch encoding (+48% embedding throughput).

### LLM upgrade
- Mistral-7B-Instruct-v0.2 → **Llama-3.1-8B-Instruct Q4_K_M** (bartowski). Better instruction following = more reliable "answer only from context" grounding.

### GPU acceleration (Blackwell)
- BF16 embeddings + TF32 matmul via `torch.set_float32_matmul_precision("high")`.
- VRAM budget: ~6.5 GB total on 8 GB card.

### Code quality
- `PDFChatApp` god class (36 edges) decomposed into `IngestController` + `QueryController` (callback-based, no tkinter imports).
- Descriptive error messages on index dimension mismatch (previously showed "Error:" with blank message).

## Migration from v0.2.x

1. Run `setup.bat` again — installs new packages (`pymupdf4llm`, `rank_bm25`, `easyocr`).
2. Run `python download_model.py` — downloads Llama 3.1 8B (~4.6 GB).
3. Delete `index_store/` — old 384-dim index is incompatible with BGE 768-dim.
4. Re-ingest your PDFs via the GUI or `python ingest.py --pdf_folder ./pdf_folder`.
5. (Optional) Delete the old `models/mistral-7b-instruct-v0.2.Q4_K_M.gguf` to free ~4.1 GB.
