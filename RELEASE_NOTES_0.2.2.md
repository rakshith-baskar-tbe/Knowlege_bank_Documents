# PDF Knowledge Bank 0.2.2

## Highlights
- Public release packaging no longer bundles your local FAISS `index_store`.
- A lightweight Windows package can be built for GitHub-friendly sharing.
- The packaged app still supports first-run model download and fresh local ingestion.

## Included in the light release folder
- `PDF_Knowledge_Bank.exe`
- Bundled Python/runtime dependencies from PyInstaller
- empty `models\` with first-run setup notes
- empty `index_store\` with first-run setup notes
- `pdf_folder\` if local PDFs are present before build

## Notes
- This release targets Windows first.
- Minimum target: Windows 10/11, NVIDIA CUDA GPU, 6 GB VRAM minimum, 8 GB RAM minimum.
- Recommended target: NVIDIA GPU with 8 GB VRAM and 16 GB system RAM.
- AMD GPUs, Apple Silicon, and CPU-only deployment are not current release targets.
- Direct in-PDF highlighting is not implemented yet; the app cites pages and shows matching text snippets instead.
- The full offline package remains too large for GitHub Release assets, so GitHub is used for the lighter package variant.
