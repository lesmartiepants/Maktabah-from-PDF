# مكتبة · Maktabah

### 🔗 Live site: **https://lesmartiepants.github.io/Maktabah-from-PDF/**

**A library of Arabic books, rebuilt from scanned PDFs as real text.**
Give it a PDF of a scanned Arabic book. A few minutes later the book is on the site as selectable, searchable, resizable text in a proper Arabic typeface, with a catalogue page, a contents list, and page numbers in the margin. There is no server and no database: GitHub does the work and hosts the result, for free on a public repository.

```
PDF link or upload  →  OCR with Nuqta-Arabic-OCR (GitHub Actions)  →  library/<book>/ (plain Markdown)  →  website (GitHub Pages)
```

## One-time setup

1. Make the repository **public** (private repositories only get 2,000 free Actions minutes a month).
2. **Settings → Pages → Build and deployment → Source: GitHub Actions.**
3. That's all. The first deploy happens after the first book is converted, or run **Actions → Deploy site → Run workflow**.

The site address is `https://<your-user>.github.io/<repo-name>/`.

## Adding a book

Pick whichever is easiest. All three do the same thing.

| | How |
|---|---|
| **A link** | **Actions → Convert book → Run workflow.** Paste a link to a PDF. Optionally type the title and author. |
| **An upload** | In the GitHub web page, open `inbox/` → **Add file → Upload files** → drop the PDF → commit. (The web uploader accepts files up to 25 MB; use a link for bigger books.) |
| **Several links** | Create `inbox/books.txt` with one link per line. You may add a title and author: `https://example.com/book.pdf \| الأيام \| طه حسين`. |

- **Links can come from any website.** Google Drive, Dropbox and OneDrive "share" links are converted to direct downloads automatically. If a link opens a web page instead of a PDF, the run says so in its summary and leaves the line in `inbox/books.txt` so you can fix it. Other links in the same batch still convert.
- **Time:** roughly 10–25 minutes for an 80-page book. The pages are read in parallel jobs of about 8 pages each (up to 20 at once), so a long book finishes in about the time of a short one; GitHub's machines vary in speed, which is the main source of variation.
- When it finishes, the commit «Add book: …» appears in the repository and the site redeploys by itself. The run's **Summary** tab lists what was added.
- Uploaded PDFs are removed from `inbox/` and kept in the repository's **Releases → sources**, so the repository stays small. The same PDF is never converted twice.

## Titles and authors

The title and author come from, in order: what you typed → archive.org's record (for archive.org links) → the PDF's own properties → the file name → the book's first pages. If the title had to be guessed, the book's `meta.json` says `"needs_review": true`; search the repository for `needs_review": true` to find those books. Fix the title, then set it to `false`.

## Fixing mistakes

OCR is about 95–99% accurate on clean print and worse on poor scans. Every page is a plain text file, so you can correct it right on GitHub:

1. Open `library/<book>/pages/NNNN.md` (the page number, four digits).
2. Click the pencil icon, edit, **Commit changes**.
3. The site rebuilds automatically (about a minute).

To change a book's details, edit `library/<book>/meta.json`:

| Field | What it does |
|---|---|
| `"title"`, `"author"` | What the site shows. |
| `"plate": "colonnade.jpg"` | Choose the archive photograph used as the book's image (`hall`, `colonnade`, `fountain` or `manuscript`). Without it, a photo is picked automatically and never changes. |
| `"tags": ["فكاهة"]` | Optional small labels shown on the featured book. |

## What's inside

```
inbox/                 drop PDFs or link lists here
library/<book>/        meta.json · plate.jpg · pages/0001.md … (the books; plain, portable Markdown)
site/                  style.css, reader.js and the archive photographs (site/plates/)
scripts/maktaba.py     fetch · plan · ocr · finalize · inbox-cleanup · build
scripts/qa.mjs         screenshots and checks of the built site
.github/workflows/     convert.yml (OCR) and pages.yml (deploy)
design/                the design options, the chosen one, and its QA screenshots
BUILD_BRIEF.md         the full specification
```

`library/` is the only thing you need to keep: it is open formats (Markdown + JSON), so the books can be moved to any other site, ebook, or search tool. `library.json` on the live site is a machine-readable catalogue.

## Running it on your own computer

```bash
python scripts/maktaba.py build --library library --site site --out _site --base-url /
python -m http.server -d _site          # http://localhost:8000
```

The build needs only Python 3.11+ and Pillow. OCR (`pip install -r requirements-ocr.txt`) is meant for GitHub Actions: it takes about 30 seconds a page on 4 CPU cores. Visual checks: `NODE_PATH=$(npm root -g) node scripts/qa.mjs` (needs Node and Playwright).

## Credits

- OCR: [Nuqta-Arabic-OCR 0.8B](https://huggingface.co/SalahALHaismawi/Nuqta-Arabic-OCR-0.8B) (Apache-2.0).
- Typefaces: Noto Naskh Arabic and Inter Tight (Google Fonts, OFL).
- Photographs: G. Eric and Edith Matson Photograph Collection, Library of Congress, public domain (`site/plates/CREDITS.md`).
- Design: direction 05 "The Cultural Index" (`design/`).
