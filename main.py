"""
main.py — PDF Knowledge Bank CLI

Usage:
    # Scan system for PDFs, ingest, then query interactively
    python main.py --scan

    # Scan + ingest all PDFs without asking (no filter prompt)
    python main.py --scan --auto

    # Scan + include an extra directory
    python main.py --scan --extra "D:\\Archive" "E:\\Reports"

    # Use a specific folder (original behaviour)
    python main.py --pdf_folder ./pdf_folder

    # Single query (no interactive loop)
    python main.py --scan --auto --query "What is the return policy?"

    # Save output to file
    python main.py --query "Summarize chapter 3" --out result.txt

    # Re-scan and re-ingest before querying
    python main.py --scan --reingest
"""

import argparse
import os
from pathlib import Path
import sys
from colorama import Fore, Style, init

# Prepend torch's bundled CUDA runtime to PATH so llama-cpp-python finds cudart64_12.dll
# This is process-local only — no system PATH changes.
try:
    import importlib.util as _ilu
    _ts = _ilu.find_spec("torch")
    if _ts:
        _tlib = str(Path(_ts.origin).parent / "lib")
        os.environ["PATH"] = _tlib + os.pathsep + os.environ.get("PATH", "")
except Exception:
    pass

from app_paths import app_root

init(autoreset=True)

BASE_DIR = app_root()

def safe_print(text):
    try:
        print(text)
    except UnicodeEncodeError:
        print(text.encode(sys.stdout.encoding, errors='replace').decode(sys.stdout.encoding))


def show_index_info():
    """Print which PDFs are currently indexed."""
    ingested = BASE_DIR / "index_store" / "ingested_files.txt"
    if ingested.exists():
        lines = ingested.read_text(encoding="utf-8").splitlines()
        lines = [l for l in lines if l.strip()]
        print(Fore.GREEN + f"  {len(lines)} PDF(s) in index")
        if len(lines) <= 10:
            for l in lines:
                safe_print(Style.DIM + f"    {l}")
        else:
            for l in lines[:5]:
                safe_print(Style.DIM + f"    {l}")
            safe_print(Style.DIM + f"    ... and {len(lines) - 5} more")
    else:
        safe_print(Style.DIM + "  (no ingested_files.txt found)")


def run_query(query: str, top_k: int, save_path: str | None):
    from query import search
    from llm import ask
    from formatter import print_colored, format_output

    print(Fore.CYAN + f"\nSearching index for: '{query}'...")
    try:
        chunks = search(query, top_k=top_k)
    except FileNotFoundError as exc:
        print(Fore.RED + str(exc))
        return

    if not chunks:
        print(Fore.RED + "No matching chunks found. Try re-ingesting or a different query.")
        return

    print(Fore.CYAN + f"Found {len(chunks)} relevant passages. Querying LLM...")
    try:
        answer = ask(query, chunks)
    except Exception as exc:
        print(Fore.RED + f"LLM error: {exc}")
        return

    print_colored(query, answer, chunks)

    if save_path:
        text_out = format_output(query, answer, chunks)
        Path(save_path).write_text(text_out, encoding="utf-8")
        print(Fore.GREEN + f"Output saved to: {save_path}")


def do_ingest(args):
    """Run ingestion from scan or folder depending on args."""
    if args.scan:
        from pdf_scanner import scan_and_select
        from ingest import ingest_files
        pdf_files = scan_and_select(
            extra_dirs=args.extra,
            auto_confirm=args.auto,
        )
        if pdf_files:
            ingest_files(pdf_files, args.chunk_size, args.overlap)
        else:
            print(Fore.RED + "No PDFs selected. Exiting.")
            raise SystemExit(1)
    else:
        from ingest import collect_pdfs_recursive, ingest_files
        pdf_files = collect_pdfs_recursive(args.pdf_folder)
        if not pdf_files:
            print(Fore.RED + f"No PDFs found in '{args.pdf_folder}' or its subfolders.")
            raise SystemExit(1)
        print(Fore.CYAN + f"Found {len(pdf_files)} PDF(s) (including subfolders). Ingesting...")
        ingest_files(pdf_files, args.chunk_size, args.overlap)


def main():
    parser = argparse.ArgumentParser(
        description="PDF Knowledge Bank — query your local PDFs using a local LLM"
    )

    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--scan", action="store_true",
                      help="Scan all system drives for PDFs, then ingest")
    mode.add_argument("--pdf_folder", default="./pdf_folder",
                      help="Use PDFs from a specific folder (default: ./pdf_folder)")

    parser.add_argument("--auto", action="store_true",
                        help="(with --scan) Ingest all found PDFs without filter prompt")
    parser.add_argument("--extra", nargs="*", default=None,
                        help="(with --scan) Extra directories to include")
    parser.add_argument("--reingest", action="store_true",
                        help="Re-scan/re-ingest before querying")
    parser.add_argument("--chunk_size", type=int, default=300)
    parser.add_argument("--overlap", type=int, default=50)
    parser.add_argument("--query", "-q", default=None,
                        help="Single query (skips interactive mode)")
    parser.add_argument("--top_k", type=int, default=5,
                        help="Number of chunks to retrieve (default 5)")
    parser.add_argument("--out", default=None,
                        help="Save output to this text file")

    args = parser.parse_args()

    index_exists = (BASE_DIR / "index_store" / "chunks.faiss").exists()

    if args.reingest or not index_exists:
        if args.reingest:
            print(Fore.YELLOW + "Re-ingesting...")
        else:
            print(Fore.YELLOW + "No index found — starting ingestion.")
        do_ingest(args)

    print(Fore.CYAN + "\nIndex status:")
    show_index_info()

    print(Fore.CYAN + "\nLoading LLM...")
    from llm import get_llm
    try:
        get_llm()
    except Exception as exc:
        print(Fore.RED + f"Could not initialize the model: {exc}")
        raise SystemExit(1)

    if args.query:
        run_query(args.query, args.top_k, args.out)
    else:
        print(Fore.GREEN + "\nPDF Knowledge Bank ready.")
        print(Style.DIM + "Type your question and press Enter.")
        print(Style.DIM + "Commands: 'rescan' to re-ingest  |  'list' to show PDFs  |  'exit' to quit\n")

        while True:
            try:
                query = input(Fore.WHITE + "Query> ").strip()
            except (EOFError, KeyboardInterrupt):
                print(Fore.YELLOW + "\nExiting.")
                break

            if not query:
                continue
            if query.lower() in ("exit", "quit", "q"):
                print(Fore.YELLOW + "Goodbye.")
                break
            if query.lower() == "list":
                show_index_info()
                continue
            if query.lower() == "rescan":
                do_ingest(args)
                print(Fore.GREEN + "Re-ingestion complete.")
                show_index_info()
                continue

            run_query(query, args.top_k, args.out)


if __name__ == "__main__":
    main()
