"""
pdf_scanner.py — Scan all Windows drives for PDF files.

Uses os.path.abspath at collection time so every path is
a fully-qualified absolute string from the start, avoiding
[Errno 22] on Windows when files are on different drives
than the working directory.
"""
import os
import string
from pathlib import Path

from colorama import Fore, Style, init

init(autoreset=True)

# Folders to skip — system / protected / noise
SKIP_DIRS = {
    "windows", "winnt", "system32", "syswow64", "winsxs",
    "programdata", "program files", "program files (x86)",
    "$recycle.bin", "system volume information", "recovery",
    "boot", "perflogs", "$windows.~bt", "$windows.~ws",
    "appdata", "cache", "temp", "tmp", "node_modules",
    ".git", "__pycache__", ".venv", "venv", "env",
    "windows.old",
}

# Path fragments that commonly contain bundled/manual/generated PDFs rather than
# the user's own document collection.
SKIP_PATH_PARTS = {
    "androidstudio",
    "arduinodata",
    "beamng",
    "blender",
    "build",
    "cache",
    "cyberpunk 2077",
    "dist",
    "games",
    "libraries",
    "matlab",
    "packages",
    "plugins",
    "resource",
    "resources",
    "site-packages",
    "steam",
    "steamapps",
    "tmp",
}


def get_windows_drives() -> list[str]:
    """Return all available drive roots as strings: ['C:\\', 'D:\\', ...]"""
    drives = []
    for letter in string.ascii_uppercase:
        root = f"{letter}:\\"
        if os.path.exists(root):
            drives.append(root)
    return drives


def should_skip(name: str) -> bool:
    return name.lower() in SKIP_DIRS or name.startswith(".")


def should_skip_path(dirpath: str) -> bool:
    parts = {part.lower() for part in Path(dirpath).parts}
    return any(part in SKIP_PATH_PARTS for part in parts)


def scan_drives(
    drives: list[str] | None = None,
    extra_dirs: list[str] | None = None,
    min_size_bytes: int = 5120,
) -> list[str]:
    """
    Walk drives and return a list of absolute path STRINGS for every PDF found.
    Paths are built with os.path.join and os.path.abspath at collection time.
    """
    if drives is None:
        drives = get_windows_drives()

    roots = list(drives)
    if extra_dirs:
        roots += [os.path.abspath(d) for d in extra_dirs if os.path.exists(d)]

    found: list[str] = []
    scanned = 0

    print(Fore.CYAN + f"\nScanning {len(roots)} drive(s): " + ", ".join(roots))
    print(Style.DIM + "Press Ctrl+C at any time to stop and use what's found.\n")

    try:
        for root in roots:
            for dirpath, dirnames, filenames in os.walk(root, topdown=True):
                scanned += 1

                if should_skip_path(dirpath):
                    dirnames[:] = []
                    continue

                # Prune in-place so os.walk skips system folders
                dirnames[:] = [
                    d for d in dirnames if not should_skip(d)
                ]

                if scanned % 500 == 0:
                    disp = dirpath[:70] if len(dirpath) > 70 else dirpath
                    print(
                        f"\r  {scanned:>6,} folders  |  {len(found):>5,} PDFs  |  {disp:<70}",
                        end="", flush=True,
                    )

                for fname in filenames:
                    if fname.lower().endswith(".pdf"):
                        # Build absolute path as a plain string right here
                        abs_path = os.path.abspath(os.path.join(dirpath, fname))
                        try:
                            if os.path.getsize(abs_path) >= min_size_bytes:
                                found.append(abs_path)
                        except OSError:
                            pass

    except KeyboardInterrupt:
        print(Fore.YELLOW + "\n\nScan interrupted — using PDFs found so far.")

    print(f"\r  {scanned:,} folders scanned  |  {len(found):,} PDFs found" + " " * 60)
    return sorted(found)


def summarise(pdf_paths: list[str]) -> None:
    from collections import defaultdict
    groups: dict[str, int] = defaultdict(int)
    total_mb = 0.0

    for p in pdf_paths:
        parts = p.split(os.sep)
        key = os.sep.join(parts[:2]) if len(parts) > 1 else parts[0]
        groups[key] += 1
        try:
            total_mb += os.path.getsize(p) / 1_048_576
        except OSError:
            pass

    print(Fore.GREEN + f"\nFound {len(pdf_paths):,} PDFs  ({total_mb:.0f} MB total)\n")
    for folder, count in sorted(groups.items(), key=lambda x: -x[1]):
        print(f"  {count:>5}  {folder}")
    print()


def prompt_filter(pdf_paths: list[str]) -> list[str]:
    print(Fore.YELLOW + "Options:")
    print("  [A] Use all found PDFs")
    print("  [F] Filter by keyword in path (e.g. 'reports', 'Higher ED')")
    print("  [D] Pick specific drives/folders")
    print("  [L] List all found PDFs")
    print()

    while True:
        choice = input(Fore.WHITE + "Choice [A/F/D/L]: ").strip().upper()

        if choice == "A":
            return pdf_paths

        elif choice == "L":
            for p in pdf_paths:
                print(f"  {p}")
            print()

        elif choice == "F":
            kw = input("  Enter keyword (case-insensitive): ").strip().lower()
            filtered = [p for p in pdf_paths if kw in p.lower()]
            print(Fore.GREEN + f"  {len(filtered)} PDFs match '{kw}'")
            if filtered:
                confirm = input("  Use these? [Y/N]: ").strip().upper()
                if confirm == "Y":
                    return filtered

        elif choice == "D":
            print("  Enter folder paths to include, one per line. Empty line to finish.")
            folders = []
            while True:
                line = input("  Folder> ").strip().lower()
                if not line:
                    break
                folders.append(line)
            if folders:
                filtered = [
                    p for p in pdf_paths
                    if any(f in p.lower() for f in folders)
                ]
                print(Fore.GREEN + f"  {len(filtered)} PDFs in selected folders")
                if filtered:
                    confirm = input("  Use these? [Y/N]: ").strip().upper()
                    if confirm == "Y":
                        return filtered

        else:
            print(Fore.RED + "  Invalid choice. Enter A, F, D, or L.")


def scan_and_select(
    extra_dirs: list[str] | None = None,
    auto_confirm: bool = False,
) -> list[str]:
    """
    Full flow: scan → summarise → filter → return selected PDF path strings.
    Returns plain strings (not Path objects) so callers can open them directly.
    """
    pdf_paths = scan_drives(extra_dirs=extra_dirs)

    if not pdf_paths:
        print(Fore.RED + "No PDFs found on this system.")
        return []

    summarise(pdf_paths)

    if auto_confirm:
        return pdf_paths

    return prompt_filter(pdf_paths)


if __name__ == "__main__":
    paths = scan_drives()
    summarise(paths)
