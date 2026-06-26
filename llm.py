"""
llm.py — Mistral-7B-Instruct wrapper via llama-cpp-python (CUDA).
"""
from pathlib import Path

import torch

from app_paths import app_root
from download_model import ensure_model_downloaded

torch.set_float32_matmul_precision("high")  # TF32 on Blackwell sm_120

BASE_DIR = app_root()
MODEL_PATH = BASE_DIR / "models" / "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf"

SYSTEM_PROMPT = """You are a precise document assistant. You answer questions ONLY using the provided PDF context.

Rules:
- Never use outside knowledge. Only use what is in the CONTEXT section.
- If the answer is not in the context, say exactly: "No answer found in the provided documents."
- Always cite the source PDF filename and page number for every claim.
- Be concise and factual."""

_llm = None


def get_llm(progress_callback=None):
    """Lazy-load the model (loads once, reused across queries)."""
    global _llm
    if _llm is not None:
        return _llm

    if progress_callback:
        progress_callback(0, "Checking local model...")

    ensure_model_downloaded(progress_callback=progress_callback)

    from llama_cpp import Llama

    print("Loading Llama-3.1-8B (CUDA)... ", end="", flush=True)
    if progress_callback:
        progress_callback(100, "Loading model into memory...")
    _llm = Llama(
        model_path=str(MODEL_PATH),
        n_ctx=8192,       # 8GB VRAM: Llama 3.1 Q4_K_M ~4.6GB + ~1.5GB KV cache fits
        n_gpu_layers=-1,  # offload ALL layers to GPU
        n_batch=512,
        verbose=False,
    )
    print("ready.")
    return _llm


def build_prompt(query: str, context_chunks: list[dict]) -> str:
    """Format retrieved chunks into a Llama 3.1 instruct prompt."""
    context_text = ""
    for i, chunk in enumerate(context_chunks, start=1):
        context_text += (
            f"\n[{i}] Source: {chunk['filename']} — Page {chunk['page']}\n"
            f"{chunk['text']}\n"
        )

    user_message = (
        f"CONTEXT:\n{context_text}\n\n"
        f"QUESTION: {query}\n\n"
        f"Answer based only on the context above. "
        f"Cite source filenames and page numbers in your answer."
    )

    # Llama 3.1 instruct format — no <|begin_of_text|>, llama-cpp adds BOS automatically
    return (
        "<|start_header_id|>system<|end_header_id|>\n\n"
        f"{SYSTEM_PROMPT}<|eot_id|>"
        "<|start_header_id|>user<|end_header_id|>\n\n"
        f"{user_message}<|eot_id|>"
        "<|start_header_id|>assistant<|end_header_id|>\n\n"
    )


def ask(query: str, context_chunks: list[dict], max_tokens: int = 512) -> str:
    """Run inference. Returns the raw response string."""
    llm = get_llm()
    prompt = build_prompt(query, context_chunks)

    response = llm(
        prompt,
        max_tokens=max_tokens,
        temperature=0.1,
        top_p=0.9,
        repeat_penalty=1.1,
        stop=["<|eot_id|>", "<|end_of_text|>"],
        echo=False,
    )
    return response["choices"][0]["text"].strip()
