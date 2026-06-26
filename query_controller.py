"""
query_controller.py — Query/AI domain: vector search and LLM inference.
Decoupled from UI; communicates via callbacks only. No tkinter imports.
"""
import threading


class QueryController:
    def __init__(
        self,
        lazy_import_fn,
        get_top_k,          # () -> int
        on_busy,            # () -> None
        on_idle,            # () -> None
        on_model_progress,  # (percent: int, message: str) -> None
        on_response,        # (query: str, answer: str, chunks: list) -> None
        on_no_results,      # () -> None
        on_error,           # (message: str) -> None
    ):
        self._lazy_import = lazy_import_fn
        self._get_top_k = get_top_k
        self._on_busy = on_busy
        self._on_idle = on_idle
        self._on_model_progress = on_model_progress
        self._on_response = on_response
        self._on_no_results = on_no_results
        self._on_error = on_error

    # ── Public ────────────────────────────────────────────────────────────────

    def run(self, query: str):
        self._on_busy()
        threading.Thread(target=self._worker, args=(query,), daemon=True).start()

    # ── Worker ────────────────────────────────────────────────────────────────

    def _worker(self, query: str):
        try:
            query_engine, err = self._lazy_import("query")
            if err:
                raise ImportError(f"query module failed:\n{err.strip().splitlines()[-1]}")

            llm_mod, err = self._lazy_import("llm")
            if err:
                raise ImportError(f"llm module failed:\n{err.strip().splitlines()[-1]}")

            chunks = query_engine.search(query, top_k=self._get_top_k())
            if not chunks:
                self._on_no_results()
                return

            llm_mod.get_llm(progress_callback=self._on_model_progress)
            answer = llm_mod.ask(query, chunks)
            self._on_response(query, answer, chunks)

        except Exception as exc:
            self._on_error(str(exc))
        finally:
            self._on_idle()
