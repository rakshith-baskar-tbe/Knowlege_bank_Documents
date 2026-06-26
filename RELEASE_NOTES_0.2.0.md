# PDF Knowledge Bank 0.2.0

## Highlights
- Packaged Windows app flow is cleaner and closer to a standalone handoff.
- GUI now supports multi-folder ingestion instead of a single folder only.
- First-launch experience is improved with an in-app onboarding panel and startup splash screen.
- Structured answers are shown in the GUI with summary, source index, and highlights.
- Scan and ingest output is less noisy and easier to trust.

## Included in the release folder
- `PDF_Knowledge_Bank.exe`
- Bundled Python/runtime dependencies from PyInstaller
- `models\` if the model exists before build
- `index_store\` if an index exists before build
- `pdf_folder\` if local PDFs are present before build

## Notes
- This release targets Windows first.
- Minimum target: Windows 10/11, NVIDIA CUDA GPU, 6 GB VRAM minimum, 8 GB RAM minimum.
- Recommended target: NVIDIA GPU with 8 GB VRAM and 16 GB system RAM.
- AMD GPUs, Apple Silicon, and CPU-only deployment are not current release targets.
- If the model file is missing before build, the app is not fully offline and will need to download it on first use.
- Direct in-PDF highlighting is not implemented yet; the app cites pages and shows matching text snippets instead.
