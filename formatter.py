"""
formatter.py — Format LLM response + retrieved chunks into structured output.
"""
import math

from colorama import Fore, Style, init

init(autoreset=True)


def _relevance_label(score: float) -> str:
    """Convert cross-encoder logit score to a readable relevance label.

    Cross-encoders return raw logits (typically -10 to +10), not 0-1 floats.
    Sigmoid maps them to probability, then we pick a label.
    """
    prob = 1.0 / (1.0 + math.exp(-max(-20.0, min(20.0, score))))
    pct = int(prob * 100)
    if pct >= 80:
        tier = "high"
    elif pct >= 50:
        tier = "medium"
    else:
        tier = "low"
    return f"{pct}% · {tier}"


def format_output(query: str, answer: str, chunks: list[dict]) -> str:
    """
    Produce a structured text output:
      - Summary (LLM answer)
      - Index (unique PDF+page references from retrieved chunks)
      - Highlights (text snippets per chunk)
    """
    lines = []

    # ── Header ───────────────────────────────────────────────────────────────
    lines.append("")
    lines.append("=" * 60)
    lines.append(f"  QUERY: {query}")
    lines.append("=" * 60)

    # ── Summary ───────────────────────────────────────────────────────────────
    lines.append("")
    lines.append("SUMMARY")
    lines.append("-" * 40)
    lines.append(answer)

    # ── Index ─────────────────────────────────────────────────────────────────
    lines.append("")
    lines.append("INDEX  (retrieved sources)")
    lines.append("-" * 40)
    for i, chunk in enumerate(chunks, start=1):
        score_pct = _relevance_label(chunk.get("score", 0))
        lines.append(
            f"  [{i}] {chunk['filename']}  —  page {chunk['page']}  "
            f"(relevance: {score_pct})"
        )

    # ── Highlights ────────────────────────────────────────────────────────────
    lines.append("")
    lines.append("HIGHLIGHTS  (top matching passages)")
    lines.append("-" * 40)
    for i, chunk in enumerate(chunks, start=1):
        snippet = chunk["text"][:300].replace("\n", " ").strip()
        if len(chunk["text"]) > 300:
            snippet += "..."
        lines.append(f"\n  [{i}] {chunk['filename']}  p.{chunk['page']}")
        lines.append(f"  {snippet}")

    lines.append("")
    lines.append("=" * 60)
    lines.append("")

    return "\n".join(lines)


def print_colored(query: str, answer: str, chunks: list[dict]):
    """Same as format_output but with terminal colors."""
    print()
    print(Fore.CYAN + "=" * 60)
    print(Fore.CYAN + f"  QUERY: " + Style.RESET_ALL + query)
    print(Fore.CYAN + "=" * 60)

    print()
    print(Fore.YELLOW + "SUMMARY")
    print(Fore.YELLOW + "-" * 40)
    print(answer)

    print()
    print(Fore.GREEN + "INDEX  (retrieved sources)")
    print(Fore.GREEN + "-" * 40)
    for i, chunk in enumerate(chunks, start=1):
        score_pct = _relevance_label(chunk.get("score", 0))
        print(
            f"  [{i}] " + Fore.WHITE + chunk["filename"] +
            Style.DIM + f"  —  page {chunk['page']}  (relevance: {score_pct}%)"
        )

    print()
    print(Fore.MAGENTA + "HIGHLIGHTS  (top matching passages)")
    print(Fore.MAGENTA + "-" * 40)
    for i, chunk in enumerate(chunks, start=1):
        snippet = chunk["text"][:300].replace("\n", " ").strip()
        if len(chunk["text"]) > 300:
            snippet += "..."
        print()
        print(
            f"  [{i}] " + Fore.WHITE + chunk["filename"] +
            Style.DIM + f"  p.{chunk['page']}"
        )
        print(Style.DIM + f"  {snippet}")

    print()
    print(Fore.CYAN + "=" * 60)
    print()
