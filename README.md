# PDF Knowledge Bank

Local PDF RAG app for Windows — answers questions strictly from your ingested documents, with full citations to file and page.

**Current version: `0.3.0`**

## Stack

| Layer | Component |
|---|---|
| PDF extraction | `pymupdf4llm` (~40× faster than pdfplumber; OCR fallback via `easyocr` for scanned PDFs) |
| Embeddings | `BAAI/bge-base-en-v1.5` · 768-dim · CUDA · BF16 |
| Vector search | `FAISS` (CPU index) + `BM25Okapi` hybrid · Reciprocal Rank Fusion |
| Reranker | `cross-encoder/ms-marco-MiniLM-L-6-v2` · CUDA |
| LLM | `Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf` via `llama-cpp-python` |
| GPU | NVIDIA Blackwell / Ada / Ampere (CUDA 12.x) · 8 GB VRAM recommended |

## Features

- Tkinter GUI + CLI
- Recursive multi-folder ingestion
- Incremental ingest — re-runs only index new files
- OCR for scanned / image-only PDFs (GPU-accelerated, no system Tesseract)
- Hybrid BM25 + dense retrieval with cross-encoder reranking
- Structured answers: safety warnings, ranked diagnoses, cited fix steps
- Source citations link to PDF files
- Local-first, fully offline after first model download

## Setup

```bat
setup.bat
python download_model.py
```

`setup.bat` creates `.venv` with Python 3.12, installs all CUDA dependencies, and verifies the GPU.

## Run

GUI:
```bat
.venv\Scripts\activate
python gui_app.py
```

CLI:
```bat
python main.py --pdf_folder ./pdf_folder
```

## Hardware requirements

| | Minimum | Recommended |
|---|---|---|
| OS | Windows 10 | Windows 11 |
| GPU | NVIDIA CUDA (8 GB VRAM) | RTX 3080 / 4080 / Blackwell |
| RAM | 16 GB | 32 GB+ |
| Disk | 12 GB free | 20 GB+ |

VRAM budget at runtime: ~4.6 GB LLM + ~0.33 GB embedder + reranker + ~1.5 GB KV cache ≈ 6.5 GB total.

## Build standalone release

Full release (bundles model):
```bat
build_release.bat
```

Light release (no model, for GitHub sharing):
```bat
build_release_light.bat
```

Model file required before building full release:
```
models\Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf
```

## Prompt & retrieval design

The structured answers are produced by the prompt in [`.prompt.md`](./.prompt.md).
The model never sees raw PDFs — only the chunks the retriever passes it.
Grounding rules force every fact (part numbers, torque values, fault codes, steps) to trace to a verbatim quote extracted before the answer is written.

### Retrieval pipeline

```
query
  → BGE encode (CUDA BF16)
  → FAISS dense search top-20
  → BM25 keyword search top-20
  → Reciprocal Rank Fusion → top-15 candidates
  → cross-encoder rerank → top-5
  → Llama 3.1 generation (temperature 0.1)
```

### Retrieval contract

Each chunk passed to the LLM must have `filename` and `page` metadata. The prompt expects:
```
[source: FILENAME | page: N]
<chunk text>
```
Changing the tag format silently breaks citations.

### Generation settings

- **Temperature 0.1** — factual, low hallucination
- **Llama 3.1 instruct format** — `<|start_header_id|>system<|end_header_id|>` template
- **Stop tokens** — `<|eot_id|>`, `<|end_of_text|>`
- **n_ctx 8192** — safe for 8 GB VRAM with Q4_K_M quantization

## Limitations

- AMD GPUs and Apple Silicon not supported
- Direct in-PDF highlight rendering not implemented (source citations + text snippets shown instead)
- Very large scanned PDFs (100+ image pages) will be slow on first ingest due to per-page OCR

## Release docs

- `CHANGELOG.md` — full version history
- `RELEASE_NOTES_0.3.0.md` — current release summary
