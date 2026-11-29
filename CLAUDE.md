# Maktabah-from-PDF

The full specification lives in **BUILD_BRIEF.md**. Read all of it before changing anything, and follow it literally. Its decisions are final unless the product owner says otherwise.

Repo-specific notes:

- `site/plates/` already contains the four toned archival plates (see `site/plates/CREDITS.md`). Do not re-download them unless a file is missing.
- `requirements-ocr.txt` and `.gitignore` already match the brief.
- Never commit PDFs, model weights, `work/`, `pages/` or `_site/`.
- Sources are generic: any PDF link or direct upload. archive.org is only an optional metadata enrichment (§4.2).
