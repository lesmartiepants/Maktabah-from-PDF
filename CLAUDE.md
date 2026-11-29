# Maktabah-from-PDF

The full specification lives in **BUILD_BRIEF.md**. Read all of it before changing anything, and follow it literally. Its decisions are final unless the product owner says otherwise.

Design:

- The selected design is **05 · The Cultural Index**. Its reference image is `design/png/05-cultural-index.jpg`, and its inspectable HTML is `design/boards/05-cultural-index.html`.
- Look at the reference before any design work.
- Follow the non-negotiables in BUILD_BRIEF.md §6.0.
- Run the visual QA loop (§6.8) after every template, CSS or JS change, and commit `design/qa/`.
- The other boards in `design/` are rejected options. Never borrow from them.

Repo-specific notes:

- `site/plates/` already contains the four toned archival plates (see `site/plates/CREDITS.md`). Do not re-download them unless a file is missing.
- `requirements-ocr.txt` and `.gitignore` already match the brief.
- Never commit PDFs, model weights, `work/`, `pages/` or `_site/`.
- Sources are generic: any PDF link or direct upload. archive.org is only an optional metadata enrichment (§4.2).
