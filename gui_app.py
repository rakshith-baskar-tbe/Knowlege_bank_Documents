import json
import multiprocessing
import os
import re
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

# Prepend torch's bundled CUDA runtime to PATH so llama-cpp-python finds cudart64_12.dll
# Process-local only — no system PATH changes.
try:
    import importlib.util as _ilu
    _ts = _ilu.find_spec("torch")
    if _ts:
        _tlib = str(Path(_ts.origin).parent / "lib")
        os.environ["PATH"] = _tlib + os.pathsep + os.environ.get("PATH", "")
except Exception:
    pass

from app_paths import app_root
from ingest_controller import IngestController
from query_controller import QueryController


if __name__ == "__main__":
    multiprocessing.freeze_support()


PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

DATA_ROOT = app_root()
APP_VERSION = (DATA_ROOT / "VERSION").read_text(encoding="utf-8").strip() if (DATA_ROOT / "VERSION").exists() else "dev"


def lazy_import(module_name):
    import importlib
    import traceback
    try:
        return importlib.import_module(module_name), None
    except Exception:
        return None, traceback.format_exc()


# ── PDFChatApp ────────────────────────────────────────────────────────────────
# Responsibilities: UI layout, overlays, display, folder list, file map.
# Ingestion and query logic live in IngestController / QueryController.

class PDFChatApp(tk.Tk):

    # ── Init ──────────────────────────────────────────────────────────────────

    def __init__(self):
        super().__init__()
        self.title(f"PDF Knowledge Bank v{APP_VERSION}")
        self.geometry("1100x850")
        self.configure(bg="#ffffff")

        self.config_file = DATA_ROOT / "app_config.json"
        self.pdf_mode = tk.StringVar(value="scan")
        self.pdf_folder = str(DATA_ROOT / "pdf_folder")
        self.selected_folders = [self.pdf_folder]
        self.top_k = tk.IntVar(value=5)
        self.sidebar_visible = True
        self.file_map = {}
        self.link_counter = 0
        self.splash_overlay = None
        self.welcome_overlay = None
        self.dont_show_var = tk.BooleanVar(value=False)

        self.setup_styles()
        self.create_layout()
        self._wire_controllers()
        self.show_startup_splash()
        self.load_file_map()
        self.after(1200, self.hide_startup_splash)
        self.after(700, self.check_first_run)
        self.after(800, self._check_modules_bg)

    def _wire_controllers(self):
        self._ingest = IngestController(
            lazy_import_fn=lazy_import,
            on_progress=lambda pct, msg: self.after(0, lambda p=pct: self._update_progress(p)),
            on_log=lambda msg: self.after(0, lambda m=msg: self._log_ingest_line(m)),
            on_complete=lambda: self.after(0, self._on_ingest_complete),
            on_error=lambda msg: self.after(0, lambda m=msg: self._on_ingest_error(m)),
            on_file_map_reload=lambda: self.after(0, self.load_file_map),
        )
        self._query = QueryController(
            lazy_import_fn=lazy_import,
            get_top_k=self.top_k.get,
            on_busy=lambda: self.after(0, lambda: self._set_busy_state(True, "AI is thinking...")),
            on_idle=lambda: self.after(0, self._restore_idle_state),
            on_model_progress=self._update_model_status,
            on_response=lambda q, a, c: self.after(0, lambda: self.append_structured_response(q, a, c)),
            on_no_results=lambda: self.after(0, lambda: self.append_text_with_links(
                "Assistant", "No relevant documents found. Try re-ingesting.", "bot"
            )),
            on_error=lambda msg: self.after(0, lambda m=msg: self.append_text_with_links("Error", m, "bot")),
        )

    # ── Startup checks ────────────────────────────────────────────────────────

    def _check_modules_bg(self):
        def _check():
            errors = []
            for mod in ["faiss", "sentence_transformers", "pdfplumber", "llama_cpp"]:
                _, err = lazy_import(mod)
                if err:
                    last_line = [l.strip() for l in err.strip().splitlines() if l.strip()][-1]
                    errors.append(f"- {mod}: {last_line}")
            if errors:
                msg = (
                    "Some modules failed to import:\n\n"
                    + "\n".join(errors)
                    + "\n\nFix: run setup.bat, then restart."
                )
                self.after(0, lambda: self.append_text_with_links("Startup Warning", msg, "bot"))
        threading.Thread(target=_check, daemon=True).start()

    # ── First-run / welcome ───────────────────────────────────────────────────

    def check_first_run(self):
        show_again = True
        if self.config_file.exists():
            try:
                with self.config_file.open("r", encoding="utf-8") as f:
                    show_again = json.load(f).get("show_instructions", True)
            except Exception:
                pass
        if show_again:
            self.show_welcome_overlay()

    def _persist_instruction_pref(self):
        if self.dont_show_var.get():
            with self.config_file.open("w", encoding="utf-8") as f:
                json.dump({"show_instructions": False}, f)

    def hide_welcome_overlay(self):
        self._persist_instruction_pref()
        if self.welcome_overlay is not None:
            self.welcome_overlay.destroy()
            self.welcome_overlay = None

    def confirm_start(self):
        self.hide_welcome_overlay()
        self.run_ingest()

    # ── Splash / overlays ─────────────────────────────────────────────────────

    def show_startup_splash(self):
        self.splash_overlay = tk.Frame(self.main_chat, bg="#ecf3ff")
        self.splash_overlay.place(relx=0, rely=0, relwidth=1, relheight=1)
        card = tk.Frame(self.splash_overlay, bg="#ffffff", bd=0, padx=30, pady=30)
        card.place(relx=0.5, rely=0.45, anchor="center")
        tk.Label(card, text="PDF Knowledge Bank", font=("Segoe UI", 20, "bold"), bg="#ffffff", fg="#1f2d3d").pack(pady=(0, 10))
        tk.Label(card, text="Initializing local PDF assistant...", font=("Segoe UI", 11), bg="#ffffff", fg="#5d6d7e").pack()
        bar = ttk.Progressbar(card, mode="indeterminate", length=260)
        bar.pack(pady=(18, 0))
        bar.start(12)

    def hide_startup_splash(self):
        if self.splash_overlay is not None:
            self.splash_overlay.destroy()
            self.splash_overlay = None

    def show_welcome_overlay(self):
        if self.welcome_overlay is not None:
            return
        self.welcome_overlay = tk.Frame(self.main_chat, bg="#eef4ff")
        self.welcome_overlay.place(relx=0.08, rely=0.08, relwidth=0.84, relheight=0.72)
        card = tk.Frame(self.welcome_overlay, bg="#ffffff", padx=28, pady=24)
        card.place(relx=0.5, rely=0.5, anchor="center")

        tk.Label(card, text="Welcome to PDF Knowledge Bank", font=("Segoe UI", 16, "bold"), bg="#ffffff", fg="#1f2d3d").pack(anchor="w", pady=(0, 10))
        tk.Message(
            card,
            text=(
                "This app runs locally on your computer.\n\n"
                "1. Choose System Scan or Local Folder mode.\n"
                "2. Add one or more folders — subfolders are scanned recursively.\n"
                "3. Click Re-Ingest Database to build the searchable index.\n"
                "4. On the first question, the Mistral model loads from the models folder or downloads once.\n"
                "5. Answers include a summary, source index, and highlights."
            ),
            font=("Segoe UI", 10), bg="#ffffff", width=470, justify=tk.LEFT,
        ).pack(anchor="w", pady=(0, 14))

        opt_frame = tk.LabelFrame(card, text="Startup Mode", bg="#ffffff", padx=10, pady=10)
        opt_frame.pack(fill=tk.X, pady=(0, 14))
        tk.Radiobutton(opt_frame, text="Scan All Drives", variable=self.pdf_mode, value="scan", bg="#ffffff").pack(anchor="w")
        tk.Radiobutton(opt_frame, text="Use Local Folders", variable=self.pdf_mode, value="folder", bg="#ffffff").pack(anchor="w")

        footer = tk.Frame(card, bg="#ffffff")
        footer.pack(fill=tk.X)
        tk.Checkbutton(footer, text="Don't show again", variable=self.dont_show_var, bg="#ffffff").pack(side=tk.LEFT)
        tk.Button(footer, text="Close", command=self.hide_welcome_overlay, bg="#dfe6e9", fg="#2d3436", relief=tk.FLAT, padx=18).pack(side=tk.RIGHT)
        tk.Button(footer, text="Start Ingestion", command=self.confirm_start, bg="#27ae60", fg="white", relief=tk.FLAT, font=("Segoe UI", 9, "bold"), padx=18).pack(side=tk.RIGHT, padx=(0, 10))

    # ── Layout ────────────────────────────────────────────────────────────────

    def setup_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Ingest.Horizontal.TProgressbar", thickness=10, troughcolor="#34495e", background="#e67e22")

    def create_layout(self):
        self.container = tk.Frame(self, bg="#ffffff")
        self.container.pack(fill=tk.BOTH, expand=True)

        self._build_sidebar()
        self._build_chat_area()

    def _build_sidebar(self):
        self.sidebar = tk.Frame(self.container, bg="#2c3e50", width=260)
        self.sidebar.pack(side=tk.LEFT, fill=tk.Y)
        self.sidebar.pack_propagate(False)

        tk.Label(self.sidebar, text="SETTINGS", font=("Segoe UI", 12, "bold"), bg="#2c3e50", fg="#ecf0f1").pack(pady=20)
        tk.Label(self.sidebar, text="PDF Source:", bg="#2c3e50", fg="#bdc3c7").pack(anchor="w", padx=20)

        for text, value in [("System Scan", "scan"), ("Local Folder", "folder")]:
            tk.Radiobutton(
                self.sidebar, text=text, variable=self.pdf_mode, value=value,
                bg="#2c3e50", fg="white", selectcolor="#2c3e50", activebackground="#2c3e50",
            ).pack(anchor="w", padx=30)

        tk.Button(self.sidebar, text="Add Folder", command=self.browse_folder,
                  bg="#34495e", fg="white", relief=tk.FLAT, pady=5, cursor="hand2").pack(fill=tk.X, padx=20, pady=10)
        tk.Button(self.sidebar, text="Remove Selected", command=self.remove_selected_folder,
                  bg="#7f8c8d", fg="white", relief=tk.FLAT, pady=5, cursor="hand2").pack(fill=tk.X, padx=20, pady=(0, 10))

        tk.Label(self.sidebar, text="Included Folders:", bg="#2c3e50", fg="#bdc3c7").pack(anchor="w", padx=20)
        self.folder_list = tk.Listbox(self.sidebar, height=6, bg="#34495e", fg="white",
                                      selectbackground="#1a73e8", relief=tk.FLAT)
        self.folder_list.pack(fill=tk.X, padx=20, pady=(6, 10))
        self.refresh_folder_list()

        ttk.Separator(self.sidebar, orient="horizontal").pack(fill=tk.X, padx=20, pady=10)

        tk.Label(self.sidebar, text="Search Depth (Top K):", bg="#2c3e50", fg="#bdc3c7").pack(anchor="w", padx=20)
        tk.Scale(self.sidebar, from_=1, to=10, variable=self.top_k, orient=tk.HORIZONTAL,
                 bg="#2c3e50", fg="white", highlightthickness=0).pack(fill=tk.X, padx=20)

        tk.Button(self.sidebar, text="Re-Ingest Database", command=self.run_ingest,
                  bg="#e67e22", fg="white", font=("Segoe UI", 9, "bold"),
                  relief=tk.FLAT, pady=8, cursor="hand2").pack(fill=tk.X, padx=20, pady=30)

        self.prog_frame = tk.Frame(self.sidebar, bg="#2c3e50")
        self.prog_lbl = tk.Label(self.prog_frame, text="", bg="#2c3e50", fg="#bdc3c7", font=("Segoe UI", 8))
        self.prog_lbl.pack(fill=tk.X)
        self.progress = ttk.Progressbar(self.prog_frame, orient=tk.HORIZONTAL, length=100,
                                        mode="determinate", style="Ingest.Horizontal.TProgressbar")
        self.progress.pack(fill=tk.X, pady=5)

    def _build_chat_area(self):
        self.main_chat = tk.Frame(self.container, bg="#f5f6f7")
        self.main_chat.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        top_bar = tk.Frame(self.main_chat, bg="#ffffff", height=60)
        top_bar.pack(fill=tk.X)
        tk.Button(top_bar, text="=", font=("Arial", 18), bg="#ffffff", relief=tk.FLAT,
                  command=self.toggle_sidebar, cursor="hand2").pack(side=tk.LEFT, padx=15)
        tk.Label(top_bar, text=f"AI Knowledge Bank v{APP_VERSION}", font=("Segoe UI", 14, "bold"), bg="#ffffff").pack(side=tk.LEFT)
        self.status_lbl = tk.Label(top_bar, text="Connected", fg="#27ae60", bg="#ffffff", font=("Segoe UI", 9))
        self.status_lbl.pack(side=tk.RIGHT, padx=20)

        self.txt_display = tk.Text(self.main_chat, bg="#f5f6f7", relief=tk.FLAT,
                                   font=("Segoe UI", 11), state=tk.DISABLED, padx=20, pady=20)
        self.txt_display.pack(fill=tk.BOTH, expand=True)
        self.txt_display.tag_configure("user", foreground="#1a73e8", font=("Segoe UI", 11, "bold"))
        self.txt_display.tag_configure("bot", foreground="#2c3e50")
        self.txt_display.tag_configure("link", foreground="#1a73e8", underline=1)
        self.txt_display.tag_bind("link", "<Enter>", lambda e: self.txt_display.config(cursor="hand2"))
        self.txt_display.tag_bind("link", "<Leave>", lambda e: self.txt_display.config(cursor=""))

        input_container = tk.Frame(self.main_chat, bg="#ffffff", pady=15, padx=20)
        input_container.pack(fill=tk.X)
        self.entry_msg = tk.Entry(input_container, font=("Segoe UI", 12), relief=tk.SOLID, borderwidth=1)
        self.entry_msg.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=10, padx=(0, 10))
        self.entry_msg.bind("<Return>", lambda e: self.send_message())
        self.btn_send = tk.Button(input_container, text="Send", command=self.send_message,
                                  bg="#1a73e8", fg="white", font=("Segoe UI", 10, "bold"),
                                  relief=tk.FLAT, padx=25, cursor="hand2")
        self.btn_send.pack(side=tk.RIGHT)

    # ── Sidebar actions ───────────────────────────────────────────────────────

    def toggle_sidebar(self):
        if self.sidebar_visible:
            self.sidebar.pack_forget()
        else:
            self.sidebar.pack(side=tk.LEFT, fill=tk.Y, before=self.main_chat)
        self.sidebar_visible = not self.sidebar_visible

    def browse_folder(self):
        path = filedialog.askdirectory()
        if path:
            normalized = os.path.abspath(path)
            if normalized not in self.selected_folders:
                self.selected_folders.append(normalized)
                self.pdf_folder = normalized
                self.refresh_folder_list()
                self.append_text_with_links("System", f"Added folder: {normalized} (subfolders included)", "bot")
            else:
                self.append_text_with_links("System", f"Folder already added: {normalized}", "bot")

    def remove_selected_folder(self):
        selection = self.folder_list.curselection()
        if not selection:
            self.append_text_with_links("System", "Select a folder from the list to remove it.", "bot")
            return
        removed = self.selected_folders.pop(selection[0])
        self.pdf_folder = self.selected_folders[-1] if self.selected_folders else str(DATA_ROOT / "pdf_folder")
        self.refresh_folder_list()
        self.append_text_with_links("System", f"Removed folder: {removed}", "bot")

    def refresh_folder_list(self):
        self.folder_list.delete(0, tk.END)
        for folder in self.selected_folders:
            self.folder_list.insert(tk.END, folder)

    # ── File map / link display ───────────────────────────────────────────────

    def load_file_map(self):
        self.file_map = {}
        ingest_log = DATA_ROOT / "index_store" / "ingested_files.txt"
        if not ingest_log.exists():
            return
        with ingest_log.open("r", encoding="utf-8") as f:
            for line in f:
                path = line.strip()
                if path:
                    self.file_map.setdefault(os.path.basename(path), []).append(path)

    def open_file(self, target):
        if target and os.path.exists(target):
            os.startfile(target)
            return
        matches = self.file_map.get(target, [])
        if len(matches) == 1 and os.path.exists(matches[0]):
            os.startfile(matches[0])
            return
        if len(matches) > 1:
            locations = "\n".join(matches[:5])
            extra = f"\n... and {len(matches) - 5} more" if len(matches) > 5 else ""
            messagebox.showwarning("Multiple Files Found", f"More than one file matches '{target}'.\n\n{locations}{extra}")
            return
        messagebox.showwarning("File Not Found", f"Cannot locate: {target}")

    def _insert_file_link(self, label, target):
        self.link_counter += 1
        tag = f"link_{self.link_counter}"
        self.txt_display.insert(tk.END, label, ("link", tag))
        self.txt_display.tag_bind(tag, "<Button-1>", lambda e, p=target: self.open_file(p))

    # ── Display ───────────────────────────────────────────────────────────────

    def append_text_with_links(self, sender, message, tag):
        self.txt_display.config(state=tk.NORMAL)
        self.txt_display.insert(tk.END, f"{sender}:\n", tag)
        for part in re.split(r"(\b[\w\-. ]+\.pdf\b)", message):
            if part.lower().endswith(".pdf"):
                self._insert_file_link(part, part)
            else:
                self.txt_display.insert(tk.END, part)
        self.txt_display.insert(tk.END, "\n\n")
        self.txt_display.see(tk.END)
        self.txt_display.config(state=tk.DISABLED)

    def append_structured_response(self, query, answer, chunks):
        self.txt_display.config(state=tk.NORMAL)
        self.txt_display.insert(tk.END, "Assistant:\n", "bot")
        self.txt_display.insert(tk.END, f"QUERY: {query}\n", "bot")
        self.txt_display.insert(tk.END, "=" * 60 + "\n\n", "bot")
        self.txt_display.insert(tk.END, "SUMMARY\n" + "-" * 40 + "\n", "bot")
        self.txt_display.insert(tk.END, answer + "\n\n", "bot")
        self.txt_display.insert(tk.END, "INDEX (retrieved sources)\n" + "-" * 40 + "\n", "bot")
        for i, chunk in enumerate(chunks, 1):
            score_pct = int(chunk.get("score", 0) * 100)
            self.txt_display.insert(tk.END, f"  [{i}] ", "bot")
            self._insert_file_link(chunk["filename"], chunk.get("filepath", chunk["filename"]))
            self.txt_display.insert(tk.END, f"  page {chunk['page']}  (relevance: {score_pct}%)\n", "bot")
        self.txt_display.insert(tk.END, "\nHIGHLIGHTS (top matching passages)\n" + "-" * 40 + "\n", "bot")
        for i, chunk in enumerate(chunks, 1):
            snippet = chunk["text"][:300].replace("\n", " ").strip()
            if len(chunk["text"]) > 300:
                snippet += "..."
            self.txt_display.insert(tk.END, f"\n  [{i}] ", "bot")
            self._insert_file_link(chunk["filename"], chunk.get("filepath", chunk["filename"]))
            self.txt_display.insert(tk.END, f"  p.{chunk['page']}\n  {snippet}\n", "bot")
        self.txt_display.insert(tk.END, "\nNote: source pages are cited, but direct PDF highlighting is not implemented yet.\n\n", "bot")
        self.txt_display.see(tk.END)
        self.txt_display.config(state=tk.DISABLED)

    # ── Query ─────────────────────────────────────────────────────────────────

    def send_message(self):
        user_query = self.entry_msg.get().strip()
        if not user_query:
            return
        self.append_text_with_links("You", user_query, "user")
        self.entry_msg.delete(0, tk.END)
        if not self.index_exists():
            self.append_text_with_links("System", "No knowledge index found yet. Click 'Re-Ingest Database' to build it first.", "bot")
            return
        self._query.run(user_query)

    def index_exists(self):
        return (DATA_ROOT / "index_store" / "chunks.faiss").exists()

    # ── Status / busy state ───────────────────────────────────────────────────

    def _set_busy_state(self, busy, status_text=None, status_color="#e67e22"):
        self.btn_send.config(state=tk.DISABLED if busy else tk.NORMAL)
        if status_text:
            self.status_lbl.config(text=status_text, fg=status_color)

    def _restore_idle_state(self):
        self.status_lbl.config(text="Connected", fg="#27ae60")
        self.btn_send.config(state=tk.NORMAL)

    def _update_model_status(self, percent, message):
        self.after(0, lambda: self.status_lbl.config(text=message, fg="#e67e22"))
        if percent < 100:
            self.after(0, lambda: self.btn_send.config(state=tk.DISABLED))

    # ── Ingest ────────────────────────────────────────────────────────────────

    def run_ingest(self):
        if self.pdf_mode.get() == "folder":
            valid = [f for f in self.selected_folders if os.path.isdir(f)]
            if not valid:
                self.append_text_with_links("Error", "Add at least one valid folder before ingesting.", "bot")
                return
        self.prog_frame.pack(side=tk.BOTTOM, fill=tk.X, padx=20, pady=20)
        self._update_progress(0)
        self.append_text_with_links("System", "Re-ingesting PDFs...", "bot")
        self._ingest.run(self.pdf_mode.get(), self.selected_folders)

    def _on_ingest_complete(self):
        self.append_text_with_links("System", "Ingestion complete. You can now ask questions.", "bot")
        self._update_progress(100)
        self.after(3000, lambda: self.prog_frame.pack_forget())

    def _on_ingest_error(self, message):
        self.append_text_with_links("Error", f"Ingest failed: {message}", "bot")
        self.after(3000, lambda: self.prog_frame.pack_forget())

    def _log_ingest_line(self, line):
        keywords = ["ingesting", "extracting", "embedding", "index saved", "warn", "error", "chunks", "scan", "found"]
        if any(kw in line.lower() for kw in keywords):
            self.append_text_with_links("Ingest", line, "bot")

    def _update_progress(self, value):
        self.progress["value"] = value
        self.prog_lbl.config(text=f"Ingesting: {value}%")


if __name__ == "__main__":
    app = PDFChatApp()
    app.mainloop()
