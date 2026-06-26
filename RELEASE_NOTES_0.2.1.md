# PDF Knowledge Bank 0.2.1

## Highlights
- Packaged Windows builds now resolve their runtime files from the release folder correctly.
- The packaged app no longer breaks on FAISS imports caused by NumPy 2.x compatibility issues.
- Release packaging is more reliable for large builds and the CI setup is easier to reproduce.
- CI linting for the GUI was fixed so the repository checks now pass more reliably.
- A lightweight distribution path is available for sharing the app without bundling the full offline model payload.

## Included in the release folder
- `PDF_Knowledge_Bank.exe`
- Bundled Python/runtime dependencies from PyInstaller
- `models\` if the model exists before build
- empty `index_store\` with first-run setup notes
- `pdf_folder\` if local PDFs are present before build

## Notes
- This release targets Windows first.
- Minimum target: Windows 10/11, NVIDIA CUDA GPU, 6 GB VRAM minimum, 8 GB RAM minimum.
- Recommended target: NVIDIA GPU with 8 GB VRAM and 16 GB system RAM.
- AMD GPUs, Apple Silicon, and CPU-only deployment are not current release targets.
- Direct in-PDF highlighting is not implemented yet; the app cites pages and shows matching text snippets instead.
- The full offline package is too large for GitHub Release assets, so GitHub is best used for source releases and lighter package variants.
