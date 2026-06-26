"""
Download Llama-3.1-8B-Instruct Q4_K_M GGUF model (bartowski).
Run once: python download_model.py
"""
import urllib.request
from pathlib import Path

from app_paths import app_root

BASE_DIR = app_root()
MODEL_DIR = BASE_DIR / "models"
MODEL_FILE = "Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf"
MODEL_PATH = MODEL_DIR / MODEL_FILE

MODEL_URL = (
    "https://huggingface.co/bartowski/Meta-Llama-3.1-8B-Instruct-GGUF"
    "/resolve/main/Meta-Llama-3.1-8B-Instruct-Q4_K_M.gguf"
)


def download_with_progress(url, dest, progress_callback=None):
    downloaded = [0]
    dest = Path(dest)
    temp_dest = dest.with_suffix(dest.suffix + ".part")

    def emit(percent: int, message: str):
        if progress_callback:
            progress_callback(percent, message)

    def reporthook(count, block_size, total_size):
        downloaded[0] = count * block_size
        if total_size > 0:
            pct = min(downloaded[0] * 100 / total_size, 100)
            mb_done = downloaded[0] / 1_048_576
            mb_total = total_size / 1_048_576
            print(f"\r  {pct:5.1f}%  {mb_done:.0f} / {mb_total:.0f} MB", end="", flush=True)
            emit(int(pct), f"Downloading model: {mb_done:.0f}/{mb_total:.0f} MB")

    print(f"Downloading {MODEL_FILE}  (~4.6 GB)...")
    emit(0, "Starting model download...")
    try:
        urllib.request.urlretrieve(url, temp_dest, reporthook=reporthook)
        temp_dest.replace(dest)
        print("\nDone.")
        emit(100, "Model download complete.")
    except Exception:
        if temp_dest.exists():
            temp_dest.unlink()
        raise


def ensure_model_downloaded(progress_callback=None) -> Path:
    MODEL_DIR.mkdir(exist_ok=True)
    if MODEL_PATH.exists():
        if progress_callback:
            progress_callback(100, "Model already present.")
        return MODEL_PATH

    try:
        download_with_progress(MODEL_URL, MODEL_PATH, progress_callback=progress_callback)
    except Exception as exc:
        raise RuntimeError(
            "Unable to download the model automatically. "
            "Check your internet connection, free disk space, and access to Hugging Face."
        ) from exc

    return MODEL_PATH


if __name__ == "__main__":
    if MODEL_PATH.exists():
        print(f"Model already exists at {MODEL_PATH}")
    else:
        ensure_model_downloaded()
        print(f"Model saved to {MODEL_PATH}")
