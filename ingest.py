"""
ingest.py — Extract, chunk, embed, and index PDFs into FAISS.

Accepts either:
  - A list of absolute path strings (from pdf_scanner)
  - A folder path string (original behaviour)

Usage:
    python ingest.py --scan               # scan system, then ingest
    python ingest.py --scan --auto        # scan, ingest all without prompting
    python ingest.py --pdf_folder D:\\mypdfs
"""
import argparse
import os
import pickle
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import faiss
import numpy as np
from sentence_transformers import SentenceTransformer

from app_paths import app_root

# Matches pymupdf4llm image placeholder markers:  **==> picture [W x H] intentionally omitted <==**
_IMG_RE = re.compile(r'\*\*==> picture \[[\d ]+x[\d ]+\] intentionally omitted <==?\*\*')

BASE_DIR = app_root()
INDEX_DIR = BASE_DIR / "index_store"
EMBED_MODEL = "BAAI/bge-base-en-v1.5"
_MAX_EXTRACT_WORKERS = min(8, os.cpu_count() or 4)


# ── Folder collection ─────────────────────────────────────────────────────────

def collect_pdfs_recursive(folder: str) -> list:
    """Walk folder and all subfolders, return sorted absolute PDF path strings."""
    root = Path(folder)
    return sorted(str(p.resolve()) for p in root.rglob("*.pdf") if p.is_file())


# ── OCR helpers ───────────────────────────────────────────────────────────────

_ocr_reader = None

def _get_ocr_reader():
    """Lazy singleton EasyOCR reader (CUDA). First call downloads ~300 MB of models."""
    global _ocr_reader
    if _ocr_reader is None:
        import easyocr
        _ocr_reader = easyocr.Reader(['en'], gpu=True, verbose=False)
    return _ocr_reader


def _ocr_page(abs_path: str, page_idx: int) -> str:
    """Render a PDF page as an image and return OCR text."""
    import pymupdf
    doc = pymupdf.open(abs_path)
    page = doc.load_page(page_idx)
    mat = pymupdf.Matrix(2.0, 2.0)   # 2× zoom → better OCR accuracy
    pix = page.get_pixmap(matrix=mat, colorspace=pymupdf.csGRAY)
    img_bytes = pix.tobytes("png")
    doc.close()
    reader = _get_ocr_reader()
    results = reader.readtext(img_bytes, detail=0, paragraph=True)
    return " ".join(results).strip()


# ── Text extraction ───────────────────────────────────────────────────────────

def extract_pages(abs_path: str) -> list[dict]:
    """Extract pages using pymupdf4llm. Falls back to EasyOCR for image-only pages."""
    import pymupdf4llm
    page_chunks = pymupdf4llm.to_markdown(abs_path, page_chunks=True)
    pages = []
    for chunk in page_chunks:
        raw   = chunk.get("text", "")
        page_num = chunk["metadata"].get("page", 0) + 1   # 0-indexed → 1-indexed

        # Remove image placeholder markers — they're noise for the embedder
        clean = _IMG_RE.sub("", raw).strip()

        # If the page was mostly/entirely images, run OCR on the rendered page
        if len(clean) < 50 and _IMG_RE.search(raw):
            try:
                clean = _ocr_page(abs_path, page_num - 1)
            except Exception:
                clean = ""

        if clean:
            pages.append({
                "filename": os.path.basename(abs_path),
                "filepath": abs_path,
                "page": page_num,
                "text": clean,
            })
    return pages


def _extract_one(abs_path: str) -> tuple:
    """Parallel extraction worker. Returns (pages, error_info_or_None)."""
    try:
        return extract_pages(abs_path), None
    except PermissionError:
        return [], (os.path.basename(abs_path), "PermissionError")
    except Exception as exc:
        return [], (os.path.basename(abs_path), type(exc).__name__)


# ── Chunking ──────────────────────────────────────────────────────────────────

def chunk_page(page: dict, chunk_size: int, overlap: int) -> list[dict]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")
    if overlap < 0:
        raise ValueError("overlap cannot be negative")
    if overlap >= chunk_size:
        raise ValueError("overlap must be smaller than chunk_size")

    words = page["text"].split()
    chunks = []
    start = 0
    while start < len(words):
        end = start + chunk_size
        chunks.append({
            "filename": page["filename"],
            "filepath": page["filepath"],
            "page": page["page"],
            "text": " ".join(words[start:end]),
        })
        start += chunk_size - overlap
    return chunks


# ── Incremental index helpers ─────────────────────────────────────────────────

def _load_existing_index():
    """Load existing FAISS index + metadata + indexed-paths set. Returns (None,[],set()) if missing."""
    index_path = INDEX_DIR / "chunks.faiss"
    meta_path  = INDEX_DIR / "metadata.pkl"
    log_path   = INDEX_DIR / "ingested_files.txt"

    if not (index_path.exists() and meta_path.exists() and log_path.exists()):
        return None, [], set()

    index = faiss.read_index(str(index_path))
    with open(meta_path, "rb") as f:
        metadata = pickle.load(f)
    already = {
        line.strip()
        for line in log_path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    }
    return index, metadata, already


# ── Core ingest ───────────────────────────────────────────────────────────────

def ingest_files(pdf_paths: list[str], chunk_size: int, overlap: int, progress_callback=None):
    """Ingest a list of absolute PDF path strings, with optional progress callback."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0")
    if overlap < 0 or overlap >= chunk_size:
        raise ValueError("overlap must be between 0 and chunk_size - 1")

    pdf_paths = [p for p in pdf_paths if os.path.exists(p)]
    if not pdf_paths:
        print("No PDF files provided.")
        if progress_callback:
            progress_callback(0, "No PDF files provided.")
        return

    # ── Incremental: skip already-indexed files ───────────────────────────────
    existing_index, existing_chunks, already_indexed = _load_existing_index()
    new_paths = [p for p in pdf_paths if p not in already_indexed]

    if not new_paths:
        print("All files already indexed — nothing to do.")
        if progress_callback:
            progress_callback(100, "All files already indexed.")
        return

    skipped_count = len(pdf_paths) - len(new_paths)
    print(f"\nIngesting {len(new_paths)} new PDF(s)"
          + (f" (skipping {skipped_count} already indexed)" if skipped_count else "") + "...")

    # ── Parallel extraction ───────────────────────────────────────────────────
    all_chunks = []
    skipped_files = []
    total_files = len(new_paths)

    with ThreadPoolExecutor(max_workers=_MAX_EXTRACT_WORKERS) as pool:
        futures = {pool.submit(_extract_one, p): p for p in new_paths}
        for i, future in enumerate(as_completed(futures)):
            pages, err = future.result()
            if err:
                skipped_files.append(err)
            else:
                for page in pages:
                    all_chunks.extend(chunk_page(page, chunk_size, overlap))
            if progress_callback:
                pct = int(((i + 1) / max(1, total_files)) * 50)
                progress_callback(pct, f"Extracting: {os.path.basename(futures[future])}")

    if skipped_files:
        print(f"Skipped {len(skipped_files)} unreadable PDF(s).")
        for name, reason in skipped_files[:10]:
            print(f"  [WARN] {name}: {reason}")
        if len(skipped_files) > 10:
            print(f"  ... and {len(skipped_files) - 10} more")
        if progress_callback:
            progress_callback(50, f"Skipped {len(skipped_files)} unreadable PDF(s)")

    print(f"Total new chunks: {len(all_chunks):,}")
    if not all_chunks:
        print("No text extracted from new PDFs.")
        if progress_callback:
            progress_callback(100, "No text extracted.")
        return

    # ── Sort by length → minimize GPU padding waste (+48% throughput) ─────────
    all_chunks.sort(key=lambda c: len(c["text"]))

    if progress_callback:
        progress_callback(50, "Generating embeddings...")
    print("\nLoading embedding model...")

    import torch
    torch.set_float32_matmul_precision("high")  # TF32 on Blackwell sm_120

    embedder = SentenceTransformer(
        EMBED_MODEL,
        device="cuda",
        model_kwargs={"torch_dtype": torch.bfloat16},  # BF16 on Blackwell
    )

    print("Embedding chunks...")
    embeddings = []
    total_chunks = len(all_chunks)
    batch_size = 128

    for batch_start in range(0, total_chunks, batch_size):
        batch = [c["text"] for c in all_chunks[batch_start:batch_start + batch_size]]
        with torch.amp.autocast("cuda", dtype=torch.bfloat16):
            batch_emb = embedder.encode(
                batch,
                batch_size=len(batch),
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=True,
            )
        embeddings.append(batch_emb)
        done = batch_start + len(batch)
        if progress_callback:
            pct = 50 + int((done / total_chunks) * 50)
            progress_callback(pct, f"Embedding: {done}/{total_chunks}")
        if done % 5 == 0 or done == total_chunks:
            print(f"[{int((done / total_chunks) * 100)}%] Embedding progress")
            sys.stdout.flush()

    new_embeddings = np.vstack(embeddings).astype(np.float32)

    # ── Merge into existing index or create fresh ─────────────────────────────
    dim = new_embeddings.shape[1]
    if existing_index is not None and existing_index.d == dim:
        print(f"Merging {len(all_chunks):,} new chunks into existing index "
              f"({existing_index.ntotal:,} vectors)...")
        existing_index.add(new_embeddings)
        merged_chunks = existing_chunks + all_chunks
        merged_index = existing_index
    else:
        if existing_index is not None:
            print("Embedding dimension changed — rebuilding full index.")
        merged_index = faiss.IndexFlatIP(dim)
        merged_index.add(new_embeddings)
        merged_chunks = all_chunks

    # ── Save ──────────────────────────────────────────────────────────────────
    INDEX_DIR.mkdir(exist_ok=True)
    faiss.write_index(merged_index, str(INDEX_DIR / "chunks.faiss"))
    with open(INDEX_DIR / "metadata.pkl", "wb") as f:
        pickle.dump(merged_chunks, f)

    all_indexed = already_indexed | set(new_paths)
    with open(INDEX_DIR / "ingested_files.txt", "w", encoding="utf-8") as f:
        f.writelines(p + "\n" for p in sorted(all_indexed))
    (INDEX_DIR / "embed_model.txt").write_text(EMBED_MODEL, encoding="utf-8")

    # ── Build BM25 index over all chunks (always rebuilt for consistency) ─────
    if progress_callback:
        progress_callback(99, "Building BM25 keyword index...")
    print("Building BM25 keyword index...")
    from rank_bm25 import BM25Okapi
    tokenized = [c["text"].lower().split() for c in merged_chunks]
    bm25 = BM25Okapi(tokenized)
    with open(INDEX_DIR / "bm25.pkl", "wb") as f:
        pickle.dump(bm25, f)

    print(f"\nIndex saved → {INDEX_DIR}/")
    print(f"  {merged_index.ntotal:,} total vectors  |  dim {dim}  |  {len(all_indexed)} source PDFs")
    print("\nReady to query:  python main.py")


# ── Folder shortcut ───────────────────────────────────────────────────────────

def ingest(pdf_folder: str, chunk_size: int, overlap: int):
    folder = os.path.abspath(pdf_folder)
    if not os.path.isdir(folder):
        print(f"Folder not found: '{folder}'.")
        return
    pdf_paths = collect_pdfs_recursive(folder)
    if not pdf_paths:
        print(f"No PDFs found in '{folder}' or its subfolders.")
        return
    print(f"Found {len(pdf_paths)} PDF(s) in '{folder}' (including subfolders)")
    ingest_files(pdf_paths, chunk_size, overlap)


# ── CLI ───────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--scan", action="store_true")
    mode.add_argument("--pdf_folder", default=None)
    parser.add_argument("--auto", action="store_true")
    parser.add_argument("--extra", nargs="*", default=None)
    parser.add_argument("--chunk_size", type=int, default=300)
    parser.add_argument("--overlap", type=int, default=50)
    args = parser.parse_args()

    if args.scan:
        from pdf_scanner import scan_and_select
        pdf_paths = scan_and_select(extra_dirs=args.extra, auto_confirm=args.auto)
        if pdf_paths:
            ingest_files(pdf_paths, args.chunk_size, args.overlap)
    else:
        ingest(args.pdf_folder or "./pdf_folder", args.chunk_size, args.overlap)
