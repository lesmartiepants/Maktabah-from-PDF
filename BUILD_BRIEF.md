# Maktaba · مكتبة — Build Brief

You are building **Maktaba**, a lightweight static website that turns scanned Arabic book PDFs into beautifully typeset, readable web pages. Everything runs on GitHub: GitHub Actions does the OCR, and GitHub Pages hosts the site. There is no server and no database.

Read this whole file before writing any code. Follow it literally. Where it gives exact code, use that code. Where it says **MUST**, do not deviate. If something here is impossible, stop and report what is impossible and why; do not invent a workaround that changes the architecture.

---

## 0. What "done" means

1. A GitHub repo containing the code and file layout in §2.
2. A workflow, **Convert book**, that:
   - takes a PDF link from **any** website (manual run), or a PDF / `.txt` link file dropped into `inbox/`. archive.org is only one possible source; most books will come from elsewhere or be uploaded directly (§4.2);
   - OCRs every page with the Nuqta model, split across parallel jobs;
   - commits the result to `library/<slug>/`;
   - redeploys the site.
3. A workflow, **Deploy site**, that builds `_site/` from `library/` and publishes it to GitHub Pages.
4. The live site, in the **Cultural Index** design (§6), shows:
   - a catalog home page;
   - one page per book, with the full transcribed text in real fonts.
5. The sample book below is converted end to end, and its page is live:
   `https://dn721807.ca.archive.org/0/items/AAskZad-0196844/Book%20آخر%20نكتة%20عالم%20الفكاهة%20والضحك%20واحلى%20100%20نكتة%20-%20الجزء%20الأول%20%5B0196844%5D%20---%20سامي%20صالح%20(مؤلف).pdf`
   It is 80 pages of clean printed scans with no text layer.
6. Every check in §9 passes.

---

## 1. Decisions already made (do not revisit)

| Topic | Decision | Why |
|---|---|---|
| OCR engine | **Nuqta-Arabic-OCR 0.8B** (`SalahALHaismawi/Nuqta-Arabic-OCR-0.8B`, Apache-2.0), run on CPU with Hugging Face `transformers`. **Not** Tesseract, **not** llama.cpp. | Benchmarked on the sample book. Tesseract got ~90% of words right, dropped a whole heading, and garbled ﷺ and punctuation. Nuqta was near-perfect, found the headings, and joined lines into paragraphs. It takes ~30 s/page on 4 CPU cores. |
| OCR output format | Nuqta's **Markdown mode** (prompt in §4.3): `#` headings, blank-line-separated paragraphs. | Gives structure for free. |
| Input image size | Render each page so the image is ≈ **2.4 megapixels**. | The model was trained at this size. At 1.2 MP it misread "النكتة" as "النكة"; at 2.4 MP it was correct. |
| Storage format | One Markdown file per page plus `meta.json`, in `library/<slug>/`. | Portable, editable in the GitHub UI, and diff-friendly. |
| Hosting | GitHub Pages, deployed by Actions (Pages source = "GitHub Actions"). | |
| Site tech | A plain Python build script that writes static HTML, one CSS file and one small vanilla JS file. **No frameworks, no npm, no bundler.** | "Super lightweight." |
| Design | Direction **05 · The Cultural Index** (§6). | Chosen by the product owner. |
| Source PDFs | Never committed to git. Inbox uploads are moved to a GitHub Release named `sources`. URL sources are just recorded in `meta.json`. | Keeps the repo small. |

---

## 2. Repository layout (create exactly this)

Already in the repo from the first commit:
- `BUILD_BRIEF.md`
- `CLAUDE.md`
- `README.md` (a placeholder; rewrite it per §8)
- `.gitignore`
- `requirements-ocr.txt`
- `inbox/.gitkeep`
- `library/.gitkeep`
- `site/plates/*.jpg` and `site/plates/CREDITS.md`
- `design/` (the README gallery, `png/` screenshots, standalone `boards/`, `assets/` and `canvas-source/`)

Create everything else.

```
.github/workflows/convert.yml     # OCR pipeline (§5.1)
.github/workflows/pages.yml       # build + deploy site (§5.2)
scripts/maktaba.py                # single CLI: fetch / plan / ocr / finalize / build (§4)
scripts/qa.mjs                    # visual QA screenshots + checks (§6.8)
design/                           # ALREADY COMMITTED: design options + the selected reference (§6.0)
design/qa/                        # QA screenshots + CHECKLIST.md written by qa.mjs (§6.8)
site/style.css                    # all styles (§6)
site/reader.js                    # all client JS (§6.6), < 4 KB
site/plates/                      # archival cover plates, committed (§6.5)
library/                          # one folder per book (§3)
inbox/.gitkeep                    # drop PDFs or .txt link files here
requirements-ocr.txt              # §4.1
README.md                         # §8
```

`_site/` is build output. Add it to `.gitignore`, along with `__pycache__/`, `*.pdf` and `work/`.

---

## 3. Data format (the "transferable" contract)

```
library/<slug>/
  meta.json
  plate.jpg            # 600px-wide toned image used as the cover (§6.5)
  pages/0001.md        # page 1 Markdown, exactly as OCR produced it (after §4.4 cleanup)
  pages/0002.md
  ...
```

`meta.json`:

```json
{
  "slug": "aaskzad-0196844",
  "title": "آخر نكتة عالم الفكاهة والضحك واحلى 100 نكتة - الجزء الأول",
  "author": "سامي صالح",
  "language": "ar",
  "pages": 80,
  "source": {
    "type": "url",
    "url": "<the link the user gave, or null for uploads>",
    "host": "archive.org",
    "pdf_url": "<direct pdf url, or the sources-release asset url for uploads>",
    "sha1": "<sha1 of the PDF bytes>",
    "archive_id": "AAskZad-0196844"
  },
  "metadata_from": {"title": "archive.org", "author": "archive.org"},
  "needs_review": false,
  "ocr": {"engine": "Nuqta-Arabic-OCR-0.8B", "mode": "markdown", "date": "2026-11-29"},
  "added": "2026-11-29",
  "plate": null
}
```

- `source.type` is `"url"` or `"upload"`.
- `source.archive_id` is present only for archive.org sources.
- `metadata_from` records which rule in §4.2 supplied the title and author.
- `needs_review` is `true` when the title or author came from a guess (the OCR heuristic, the file name or the fallback) rather than from the user, the source site, or the PDF's own metadata. The site shows nothing different for these books, but the README tells the owner to check them.

- Page files are 4-digit, 1-based, one per PDF page, including blank pages (blank → an empty file).
- A human may edit any page file or `meta.json` by hand. The build MUST treat them as the source of truth and never re-OCR an existing book unless explicitly asked.

---

## 4. `scripts/maktaba.py`

Python ≥ 3.11. Use `argparse` subcommands. Standard library only, plus the packages below. The OCR-only packages (torch, transformers…) MUST be imported inside the `ocr` command, so `build` runs with only the standard library and Pillow.

### 4.1 `requirements-ocr.txt`

```
--extra-index-url https://download.pytorch.org/whl/cpu
torch
torchvision
transformers>=5.24
accelerate
pillow
pypdfium2
```

Notes:

- `torchvision` is REQUIRED. Without it, `AutoProcessor` fails with `Qwen3VLVideoProcessor requires the Torchvision library`.
- The CPU wheels are what was tested (torch 2.15.0+cpu, transformers 5.24.1).
- You will see log lines like "`causal_conv1d` … falling back to reference implementation". Those are expected; ignore them.

### 4.2 Subcommands

**`fetch --source <url-or-path> [--title T] [--author A] --work work/`**

- Downloads the PDF to `work/<slug>/source.pdf`, or copies it if `--source` is a local path.
- Writes `work/<slug>/meta.partial.json`.
- Prints one JSON line: `{"slug":…, "pages":N}`.
- **Sources are generic.** Do not assume any particular website. The common cases are:
  - (a) a direct PDF link on any host;
  - (b) a PDF uploaded to `inbox/`;
  - (c) occasionally an archive.org link.
  archive.org gets a small optional enrichment step (below). Everything else MUST work without it.

- **Downloading a URL:**
  1. Rewrite known share links to direct downloads first:
     - **Google Drive**: `drive.google.com/file/d/<ID>/…` or `…open?id=<ID>` → `https://drive.usercontent.google.com/download?id=<ID>&export=download&confirm=t`.
     - **Dropbox**: replace `dl=0` with `dl=1` (add `dl=1` if absent).
     - **OneDrive / SharePoint**: add `download=1`.
     - **GitHub**: `github.com/<o>/<r>/blob/<ref>/<path>` → `https://raw.githubusercontent.com/<o>/<r>/<ref>/<path>`.
  2. Download with `urllib.request`:
     - follow redirects;
     - send a browser-like User-Agent;
     - 300 s timeout;
     - stream to disk;
     - abort above 500 MB.
  3. **Validate**: the first 5 bytes MUST be `%PDF-`.
     - If they are not, fail this source with a clear message naming the URL and the content type received (e.g. "got text/html — this link is a web page, not a PDF file; use the direct download link").
     - Continue with the other sources. One bad link must not sink the whole run. Exit non-zero only if every source failed.
  4. Open the file with `pypdfium2`. If it is encrypted or unreadable, fail it the same way.
  5. Page count = `len(pypdfium2.PdfDocument(path))`.
  6. Uploads (local paths) skip steps 1–2 but still go through 3–5.

- **Title / author resolution**: try the rules below in order, per field, and stop at the first non-empty value. Record which rule won in `metadata_from`.
  1. **CLI** `--title` / `--author`, or the `.txt` line syntax `URL | title | author`.
  2. **Source site metadata**, archive.org only. Use it only if the host ends with `archive.org`. If any request fails, skip silently.
     - The identifier is the path segment after `/items/`, `/download/` or `/details/`.
     - GET `https://archive.org/metadata/<id>`.
     - title = `metadata.subject` if it is a non-empty string, else the cleaned `metadata.title`;
     - author = `metadata.creator`, cleaned.
     - For a `/details/` URL, download the first file whose name ends `.pdf` from `https://archive.org/download/<id>/<urlencoded name>`.
     - For the sample, expect the title `آخر نكتة عالم الفكاهة والضحك واحلى 100 نكتة - الجزء الأول` and the author `سامي صالح`.
  3. **The PDF's own metadata**: `pdf.get_metadata_dict()` keys `Title` / `Author`. Ignore them if empty, or if they look machine-generated:
     - they match `^(untitled|microsoft word|document|scan|img|page)` (case-insensitive);
     - they end with a file extension;
     - they contain no letters.
  4. **The file name** (from the URL path, URL-decoded, or the uploaded file name, without `.pdf`). Clean it in order:
     1. Replace `_` with spaces.
     2. Remove a leading `Book `.
     3. Remove `[...]` and `{...}`.
     4. Split on `---`, ` -- ` or ` - ` (the last one only if exactly one occurs): left is the title, right is the author.
     5. Trim.
     6. Reject the title if it is mostly digits / hex / a UUID, or is under 3 letters (names like `0196844.pdf`, `download.pdf`, `file.pdf`).
  5. **The OCR text** (applied later, in `finalize`, only if the title is still empty or came from rule 4 and was rejected): take the first `#` heading found on pages 1–3. If there is none, take the longest line under 80 chars on page 1. The author stays empty unless page 1 has a short line (under 40 chars) right after that title line.
  6. **Fallback**: title `"كتاب بلا عنوان"`; author empty, and the site hides the author line.

  Cleanup applied to every value:
  - remove `(مؤلف)`, `(مترجم)`, `(محقق)` and any trailing `(…)`;
  - collapse whitespace;
  - strip surrounding punctuation;
  - Unicode-normalise to NFC.

  Set `needs_review = true` if either field came from rule 4, 5 or 6.

- **Slug** (URL-safe and stable; Arabic titles are fine because the slug is independent of them):
  - archive.org: the identifier, lower-cased.
  - Otherwise: the ASCII letters and digits of the file name, lower-cased, joined by `-`, at most 40 chars. Use it only if it has at least 4 letters and isn't a generic name (`download`, `file`, `document`, `book`, `scan`). Else use `book-` + the first 8 hex chars of the PDF's sha1.
  - If `library/<slug>/` already exists **and** has the same sha1 recorded in its `meta.json` (`source.sha1`, which you also store), skip the source as a duplicate and log it. If it exists with a different sha1, add `-2`, `-3`, ….

**`plan --work work/ --max-shards 20 --pages-per-shard 8`**

- Reads every `work/*/meta.partial.json`.
- Prints a JSON array for the Actions matrix: `[{"slug":…, "first":1, "last":20}, …]`.
- Shards per book = `min(max_shards, ceil(pages / pages_per_shard))`, with pages spread evenly.

**`ocr --pdf P --out DIR --first F --last L`**

- Writes `DIR/NNNN.md` for each page F..L.
- Skips pages whose file already exists, so it is resumable.
- Exact algorithm in §4.3.

**`finalize --work work/<slug> --pages-dir DIR --library library/`**

- Creates `library/<slug>/`, copies the pages in, and writes the final `meta.json` (adds `pages`, `ocr`, `added`).
- Applies title rule 5 (OCR text) where §4.2 says to.
- Creates `plate.jpg` (§6.5).
- Asserts that the number of page files equals `pages`. Exit non-zero otherwise.

**`build --library library/ --site site/ --out _site/ [--base-url /repo-name/]`**

- Writes the static site (§6).

### 4.3 OCR algorithm (use this code; it was tested)

```python
import math, re, torch, pypdfium2 as pdfium
from PIL import Image, ImageOps
from transformers import AutoModelForImageTextToText, AutoProcessor

REPO = "SalahALHaismawi/Nuqta-Arabic-OCR-0.8B"
PROMPT = ("Convert this document to Markdown: headings, paragraphs, lists and tables in reading order. "
          "Include only the diacritics visible in the image.")
TARGET_PX = 2_400_000

def load_model():
    torch.set_num_threads(os.cpu_count() or 4)
    proc = AutoProcessor.from_pretrained(REPO)
    model = AutoModelForImageTextToText.from_pretrained(REPO, dtype=torch.bfloat16)
    model.eval()
    return proc, model

def render(pdf, i):                       # i is 0-based
    # Do NOT render straight at the target size. pdfium's direct downscale of a large scan aliases away
    # the dots of letters like ت: on the sample book every "النكتة" came out as "النكة". Render at
    # >= 300 dpi first, then Lanczos-downsample (this is the path that was benchmarked).
    page = pdf[i]
    w, h = page.get_size()                # points
    scale = math.sqrt(TARGET_PX / (w * h))
    big = page.render(scale=max(scale * 2, 300 / 72), grayscale=True).to_pil().convert("RGB")
    return big.resize((round(w * scale), round(h * scale)), Image.LANCZOS)

def is_blank(im):
    g = ImageOps.grayscale(im)
    dark = sum(g.histogram()[:128])
    return dark / (g.width * g.height) < 0.002

def transcribe(proc, model, im):
    msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": PROMPT}]}]
    inp = proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True,
                                   return_tensors="pt", enable_thinking=False)
    with torch.inference_mode():
        out = model.generate(**inp, max_new_tokens=4096, do_sample=False)
    return proc.decode(out[0, inp["input_ids"].shape[1]:], skip_special_tokens=True)
```

For each page:

1. Render it.
2. If the page is blank, write an empty file.
3. Otherwise transcribe, clean up (§4.4) and write the file as UTF-8 with a trailing newline.
4. Log `page N/T  secs  chars`.

Measured speed on 4 cores: ~30 s per 2.4 MP page; the model loads in ~7 s.

### 4.4 OCR cleanup (apply in this order)

1. Remove `<think>…</think>` blocks (DOTALL).
2. Remove Markdown code fences (```` ``` ```` lines) if the model wrapped the output in them.
3. Collapse runs of the same non-empty line repeated 3+ times into one. This guards against generation loops.
4. Strip trailing whitespace on each line; collapse 3+ blank lines to 1.
5. Do NOT "fix" Arabic spelling. Do NOT convert digits. Keep `ﷺ` and diacritics as produced.

---

## 5. Workflows

### 5.1 `.github/workflows/convert.yml`

Triggers:

- `workflow_dispatch` with inputs:
  - `url` (required string);
  - `title` (optional);
  - `author` (optional).
- `push` to `main` with `paths: ['inbox/**']`.

Settings:

- `concurrency: {group: convert, cancel-in-progress: false}`.
- `permissions: {contents: write}` at the top level.

Jobs:

1. **`prepare`** (ubuntu-latest, 10 min timeout)
   - Steps:
     - Check out.
     - Set up Python 3.12.
     - `pip install pillow pypdfium2`.
     - Collect sources:
       - dispatch → the `url` input;
       - push → every `inbox/*.pdf` and every non-empty, non-`#` line of `inbox/*.txt`. A line may be `URL` or `URL | title | author`.
     - A source that fails `fetch` is reported in the job summary (`$GITHUB_STEP_SUMMARY`), with the reason, and left in `inbox/`. The run continues with the rest.
     - Run `maktaba.py fetch` for each source.
     - Run `maktaba.py plan`.
   - Upload `work/` as artifact `work` (retention 3 days).
   - Output `matrix` (the plan JSON) and `has_work` (`true` if the plan is non-empty).
2. **`ocr`**
   - `needs: prepare`, `if: needs.prepare.outputs.has_work == 'true'`.
   - `strategy: {fail-fast: false, matrix: {include: ${{ fromJSON(needs.prepare.outputs.matrix) }}}}`, `timeout-minutes: 300`.
   - Steps:
     - Check out.
     - Set up Python 3.12 with `cache: pip` and `cache-dependency-path: requirements-ocr.txt`.
     - `actions/cache@v4` on `~/.cache/huggingface` with key `nuqta-0.8b-v1`.
     - `pip install -r requirements-ocr.txt`.
     - Download artifact `work`.
     - `python scripts/maktaba.py ocr --pdf work/${{ matrix.slug }}/source.pdf --out pages/${{ matrix.slug }} --first ${{ matrix.first }} --last ${{ matrix.last }}`.
   - Upload `pages/${{ matrix.slug }}` as artifact `pages-${{ matrix.slug }}-${{ matrix.first }}`.
3. **`assemble`**
   - `needs: [prepare, ocr]`.
   - Steps:
     - Check out with `fetch-depth: 0`.
     - Download `work`.
     - Download all `pages-*` artifacts with `merge-multiple: false` into `pages-in/`, then merge per slug with a shell loop.
     - Run `finalize` for each slug.
     - For each inbox PDF that was processed:
       - `gh release view sources || gh release create sources --title "Source PDFs" --notes "Original scans"`;
       - `gh release upload sources <file> --clobber`;
       - set `meta.source.pdf_url` to the asset URL;
       - `git rm` the inbox file.
     - Remove processed `inbox/*.txt` lines the same way (delete the file if it ends up empty).
     - Commit as `github-actions[bot]` with message `Add book: <title>` (one commit for all books in the run).
     - `git pull --rebase` then `git push`, retrying 3 times.
   - `GH_TOKEN: ${{ github.token }}`.
4. **`deploy`**
   - `needs: assemble`.
   - `uses: ./.github/workflows/pages.yml`.
   - `permissions: {contents: read, pages: write, id-token: write}`.

**IMPORTANT:** pushes made with `GITHUB_TOKEN` do not trigger other workflows. That is why `deploy` calls `pages.yml` directly instead of relying on the push.

### 5.2 `.github/workflows/pages.yml`

- Triggers:
  - `push` to `main` with paths `library/**`, `site/**`, `scripts/**`;
  - `workflow_dispatch`;
  - `workflow_call`.
- `concurrency: {group: pages, cancel-in-progress: true}`.
- Job `build`:
  - Check out with `ref: ${{ github.event.repository.default_branch }}`. This is REQUIRED so that a call from `convert.yml` sees the commit it just pushed.
  - Set up Python 3.12; `pip install pillow`.
  - `python scripts/maktaba.py build --library library --site site --out _site --base-url "/${{ github.event.repository.name }}/"`.
  - `actions/upload-pages-artifact@v3` with `path: _site`.
- Job `deploy`:
  - `needs: build`, `environment: {name: github-pages, url: ${{ steps.d.outputs.page_url }}}`.
  - `actions/deploy-pages@v4` with `id: d`.
- Permissions: `pages: write`, `id-token: write`, `contents: read`.

---

## 6. The site — design direction 05 "The Cultural Index"

The look is a **modern cultural institution documenting living knowledge**: a museum catalogue, not an old document.

- A small masthead.
- Numbered entries.
- Hairline rules and fine annotation lines with dot ends.
- Green duotone archival photographs as plates.
- A delicate Naskh paired with a quiet grotesk.
- Generous white space.

### 6.0 Design fidelity: read before writing any CSS

**The selected direction is 05 · The Cultural Index. Its reference is in the repo:**

- `design/png/05-cultural-index.jpg` (and `@2x.jpg`): what the site MUST look like. **Open and look at it before you start §6, and again before every design commit.**
- `design/boards/05-cultural-index.html`: the same board as inspectable HTML. When a size, colour, weight or spacing is unclear, open this file with Playwright and read the value with `getComputedStyle`. Do not guess.
- `design/README.md`: all seven explored directions. Directions 01–04, 06 and 07 were **rejected**. Never take colours, fonts, motifs or layouts from them.

The board is a composition sheet, not a page: it shows the home spread, the numbered index, a reader excerpt, and swatches. Build real pages from its components per §6.2–§6.3. Do **not** put the swatches, the "05 · …" label strip or the type specimen on the site.

**Non-negotiables.** Each is a pass/fail item in the QA checklist (§6.8).

1. **Colour.** Only the tokens in §6.1. No new colours, tints or opacity tricks to make new colours, except `rgba(42,58,51,α)` for the spread gutter shadow and drop shadow.
2. **Type.** Only Noto Naskh Arabic and Inter Tight, with only the weights loaded in §6.1. Arabic reading text, titles and the pull-quote are always Naskh. Labels, nav, numerals, captions and buttons are Inter Tight.
3. **Hairlines over boxes.** Structure comes from 1px rules, thin vertical rules and white space, never from cards with borders, rounded corners or shadows. `border-radius: 0` everywhere. The only shadow is the featured spread's. The only gradient is the spread's gutter.
4. **Annotation lines** (1px line + 7px dot + label chip) are the signature element. They appear on the featured plate (2 callouts) and on the book page's plate (1 callout). Never remove them, including on mobile.
5. **Numbered entries.** Every book in the index has its big Arabic-Indic numeral above a hairline. The featured book shows "المدخل ٠٠N".
6. **Imagery.** Use only toned plates (green duotone; cyanotype allowed for `manuscript.jpg`). Never show a raw colour photo, a raw page scan, a stock image, an icon set or an emoji. Every book's image is a curated toned photo (§6.5, "Covers" in §11); with `--covers page` it is the green-toned page-1 plate instead. A lilac tile with the title in Naskh 700 is allowed only as the fallback when no image can be made.
7. **White space is part of the design.** Keep the large empty area under the pull-quote on the spread's right page. Never fill it with extra content.
8. **Arabic is never letter-spaced, transformed or set vertically.** Letter-spacing is allowed only on Latin text.
9. **No frameworks or UI kits**: no Tailwind, Bootstrap, icon fonts or component libraries. Hand-written CSS, one file.
10. **Real content only.** No lorem ipsum, invented numbers, or fake books. Empty states say so plainly (e.g. "لا توجد كتب بعد").

**Type scale** (desktop ≥ 900px → mobile < 900px). These values are measured from the board; use them exactly.

| Element | Font | Weight | Size desktop → mobile | Line-height | Colour |
|---|---|---|---|---|---|
| Masthead "مكتبة" | Naskh | 700 | 22 → 20px | 1.4 | forest |
| Masthead subtitle, nav | Inter Tight | 400 / 500 | 13px | 1.5 | muted / forest |
| Section label ("المدخل ٠٠١ — …", "دراسة بصرية") | Inter Tight | 600 | 12px, `letter-spacing: .08em` only if Latin | 1.4 | ink |
| Pull-quote | Naskh | 700 / 400 alternating | 46 → 30px | 1.32 | ink-deep |
| Attribution, metadata lines | Inter Tight | 400 | 13px | 1.5 | muted |
| Page-range numerals "001–080" | Inter Tight | 300 | 72 → 48px, `letter-spacing: -.02em` | 0.95 | forest |
| Index numerals "١ ٢ ٣" | Inter Tight | 600 | 76 → 56px | 0.9 | forest |
| Index entry title | Naskh | 700 | 19px | 1.4 | forest |
| Book title (book page h1) | Naskh | 700 | 40 → 28px | 1.35 | forest |
| Book heading h2 / h3 | Naskh | 700 | 30 / 23 → 24 / 20px | 1.4 | forest |
| Reading text | Naskh | 400 | `var(--read-size)` 1.25rem (user adjustable) | 2 | text |
| Captions, annotation chips, margin page markers | Inter Tight | 500 | 12px | 1.6 | muted / forest |
| Button | Inter Tight | 500 | 15px, padding 13px 26px | 1 | chalk on forest |
| Tag chip | Inter Tight | 600 | 12px, padding 4px 10px | 1.4 | forest on lilac |

**Spacing.** Use only 4, 8, 12, 16, 18, 22, 24, 28, 32, 40, 48, 56 and 80px. Page side padding is 56px desktop, 20px mobile. The content max-width is 1488px. The reading column is 38rem.

**Mobile behaviour (< 900px)**, defined here because the board is desktop-only:

- The spread stacks, right page (quote) first, then the plate page. Drop the gutter shadow; keep the drop shadow.
- The plate keeps both annotation callouts (chips may wrap).
- The index grid has 2 columns, and 1 column under 560px.
- Reader margin markers become inline chips (§6.3).
- Nothing scrolls horizontally.

### 6.1 Tokens (put on `:root` in `style.css`)

```css
:root{
  --sage:#DDE3D6; --forest:#2A3A33; --chalk:#F4F3EE; --lilac:#B7ACCF;
  --ink:#3E9068;  --ink-deep:#2F7A57; --paper:#E9ECE4; --rule:#C9CFC2; --muted:#4B5A52;
  --bg:var(--paper); --surface:var(--chalk); --text:var(--forest);
  --naskh:'Noto Naskh Arabic', serif; --grotesk:'Inter Tight', 'Noto Naskh Arabic', sans-serif;
  --measure:38rem; --read-size:1.25rem;
}
:root[data-theme="night"]{ --bg:#18211D; --surface:#1F2B26; --text:#E6EAE2; --muted:#A9B5AC; --rule:#33443C; --ink:#8CC5A5; --ink-deep:#A7D6BB; }
:root[data-theme="sage"]{ --bg:#D3DACB; --surface:var(--sage); }
@media (prefers-color-scheme: dark){ :root:not([data-theme]){ --bg:#18211D; --surface:#1F2B26; --text:#E6EAE2; --muted:#A9B5AC; --rule:#33443C; --ink:#8CC5A5; --ink-deep:#A7D6BB; } }
body{ margin:0; background:var(--bg); color:var(--text); font-family:var(--grotesk); }
```

Fonts: a single Google Fonts link in every page `<head>`:
`https://fonts.googleapis.com/css2?family=Noto+Naskh+Arabic:wght@400;500;700&family=Inter+Tight:wght@300;400;500;600&display=swap`
plus `<link rel="preconnect">` to `fonts.googleapis.com` and `fonts.gstatic.com`.

Rules:

- Every page is `<html lang="ar" dir="rtl">`.
- Use Arabic-Indic digits (٠١٢٣٤٥٦٧٨٩) in Arabic UI text. The Latin numerals in the masthead range ("001–080") stay Latin, as in the design.
- Hairlines are `1px solid var(--forest)` (or `var(--rule)` when lighter).
- No border-radius, no shadows except the spread's soft drop shadow, no gradients except the spread's gutter shadow.

### 6.2 Home page `index.html`

Top to bottom:

1. **Masthead** (small)
   - Right: "مكتبة" in Naskh 700, 22px, then the grey subtitle "فهرس ثقافي للكتب العربية" (13px).
   - Left: nav links "الفهرس" (anchor `#index`) and "عن المكتبة" (`about.html`), 13px weight 500.
   - A 1px forest rule underneath.
2. **Featured spread** for the most recently added book. Desktop: a two-column "open book" on `--surface`, with a soft shadow and a vertical gutter gradient down the centre.
   - Right page:
     - Small label "المدخل ٠٠١ — أُضيف حديثًا" (12px, 600, `--ink`). The number is the book's index number.
     - A 1px `--ink` vertical rule beside a large Naskh pull-quote (46px desktop / 30px mobile, `--ink-deep`).
       - Quote = the first sentence of the book's first body paragraph that is ≥ 60 chars, cut at the first `.` `؛` `،` or `؟` after 80 chars, max 140 chars.
       - Wrap it in « ».
       - Alternate weights by clause: split on `،`, even clauses 700, odd clauses 400.
     - Attribution "<author> — <title>، ص <page>".
     - A forest button "اقرأ الكتاب" linking to the book.
     - The muted line "<N> صفحة · نص كامل · قابل للبحث".
   - Left page:
     - Small label "دراسة بصرية".
     - Thin numerals `001–<NNN>` (the page range, Inter Tight 300, 72px, LTR) next to a 1.5px vertical rule.
     - The book's `plate.jpg` filling the rest, with **two annotation callouts**. Each callout is a 1px line with a 7px dot at the image end and a label chip on `--surface`. Position them absolutely as % of the image:
       - Callout 1 (top area): "المصدر: <source.host>" for links (e.g. "المصدر: archive.org", "المصدر: drive.google.com"), or "المصدر: رفع مباشر" for uploads.
       - Callout 2 (bottom area): "التعرّف الضوئي: Nuqta OCR".
     - Caption under the plate in 12px muted text, from the plate's credit line (§6.5).
3. **Numbered index** `id="index"`
   - A `--sage` band with a search `<input type="search">` with a visible label "ابحث في الفهرس" at the top.
   - Then a 4-column grid (2 on tablet, 1 on phone) of entries. Each entry is an `<a>` containing:
     - a big numeral (Arabic-Indic, 76px, weight 600);
     - a 1px rule;
     - the plate thumbnail (240px tall, `object-fit:cover`) **with the title and author printed on it**, on a solid band across its bottom (below).
   - **The label band** (decided by the product owner, replaces the earlier separate title/author lines): a SOLID `--forest` band with `--chalk` title (Naskh 700, 19px, at most 3 lines, then «…») and `--sage` "<author> · <N> ص" (13px). It never sits directly on the photo, so the text stays legible whatever the image looks like, and its colours do not change with the theme. Contrast is ≥ 7:1 (title) and ≥ 4.5:1 (meta), checked by `qa.mjs`. The band must not cover more than 60% of the thumbnail. With no author, the line shows only the page count.
   - The search filters entries by title and author, client-side.
4. **Footer**
   - A 1px rule.
   - "مكتبة — نصوص عربية مُستعادة من المسح الضوئي" and the credit line "صور الألواح: مجموعة ماتسون، مكتبة الكونغرس (ملك عام)".

### 6.3 Book page `books/<slug>/index.html`

1. The same small masthead, linking home.
2. **Title block**:
   - the numeral "المدخل ٠٠١";
   - the title (Naskh 700, 40px);
   - the author;
   - a muted metadata row: pages · source link ("المصدر") · "النص الأصلي (PDF)" link · "تنزيل النص (Markdown)" link to `book.md`.
   - Optionally the plate on the left at 320px wide with one annotation callout.
3. **Contents (فهرس المحتويات)**
   - Built from the headings.
   - A numbered list where each item is: Arabic-Indic number, a 1px dotted leader line, the heading text, and the page number (ص N). Each links to the heading anchor.
   - Hide it if there are fewer than 2 headings.
4. **Reader**: a two-column grid, `article` (max-width `var(--measure)`) and `aside.margin` (140px). The margin sits on the left in RTL and holds the page markers.
   - Body text: Naskh 400, `var(--read-size)`, line-height 2, `text-align: justify`, `hyphens: none`. Paragraph spacing 0.9em.
   - Book headings `#` → `<h2>` (Naskh 700, 1.9rem), `##` → `<h3>` (1.45rem), `###` → `<h4>`. The original book's `#` titles become h2, because h1 is the book title.
   - **Page markers**: at the start of each source page, insert `<a class="pg" id="p{N}" href="#p{N}">ص {N-arabic}</a>`.
     - Desktop: `.pg{position:absolute; left:-10rem; width:8rem; font:600 12px var(--grotesk); border-top:1px solid var(--rule)}`. The `article` is `position:relative`. With `top:auto`, the marker sits at its line's height in the margin.
     - Under 900px: the margin column disappears and `.pg` becomes an inline chip (`position:static; display:inline-block; padding:0 .4em; border:1px solid var(--rule); margin-inline:.3em`).
   - **Cross-page paragraph joining (build time)**:
     - If a page's last block is a paragraph that does NOT end with `. ؟ ! : » " … )` or `.`, and the next non-empty page starts with a paragraph (not a heading), merge the two paragraphs with a space.
     - Put the next page's marker inline at the join point.
   - Empty pages produce only their marker.
5. **Reader controls**: a sticky bottom bar (`--surface`, top hairline), each button ≥ 44×44 with an `aria-label`:
   - "أ−" and "أ+" (font size, 1.0–1.75rem in 0.125 steps);
   - three theme swatches (chalk / sage / night) that set `data-theme` on `<html>`;
   - "المحتويات" (scrolls to contents).
6. A **progress hairline** (3px, `--ink`) fixed to the top, showing scroll progress.

### 6.4 Markdown → HTML (write your own, ~80 lines, no dependency)

Support only:

- ATX headings `#`…`###`;
- paragraphs (blocks separated by blank lines; join a block's inner lines with a space);
- `- ` and `1. ` lists;
- `**bold**`;
- HTML tables. If a block starts with `<table`, keep only the tags `table thead tbody tr th td` with the attributes `colspan` and `rowspan`, and escape everything else.

HTML-escape all text. Heading ids: `h-{page}-{n}`.

### 6.5 Plates (cover images)

A plate is a green duotone image used as the book's visual.

**Default**: `finalize` makes `plate.jpg` from the book's **page 1** rendered at ~1.2 MP and toned with `GREEN` below, 600px wide, JPEG quality 80. If `meta.plate` names a file in `site/plates/`, use that file instead.

**Curated plates: already committed** in `site/plates/` (`hall.jpg`, `colonnade.jpg`, `fountain.jpg`, `manuscript.jpg`, plus `CREDITS.md`). Regenerate one only if it is missing, using this recipe:

- Download each image below once.
- Tone it with `GREEN`, except `manuscript` which uses `CYAN`.
- Crop off the black glass-plate border (≈4–5% each side).
- Save 900px wide as JPEG quality 80.
- Write `site/plates/CREDITS.md` listing the sources.

All are public domain (Library of Congress, G. Eric and Edith Matson Photograph Collection). The base URL is `https://tile.loc.gov/storage-services/service/pnp/matpc/`:

| File | Path |
|---|---|
| `hall.jpg` | `00600/00633v.jpg` (Azem Palace dining hall, Damascus) |
| `colonnade.jpg` | `00600/00625v.jpg` |
| `fountain.jpg` | `01100/01156v.jpg` |
| `manuscript.jpg` | `03000/03026v.jpg` |

Send a generic User-Agent header and wait 1 second between requests.

Tone function (tested):

```python
from PIL import Image, ImageOps
GREEN = [(0, "#1E4D3A"), (0.45, "#3E9068"), (1, "#F4F3EE")]
CYAN  = [(0, "#132F6E"), (0.5, "#2D57A8"), (1, "#EEF1F7")]
def tone(im, stops):
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    rgb = lambda h: tuple(int(h.lstrip("#")[i:i+2], 16) for i in (0, 2, 4))
    stops = [(p, rgb(c)) for p, c in stops]
    lut = []
    for ch in range(3):
        for v in range(256):
            t = v / 255
            for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
                if p0 <= t <= p1:
                    k = (t - p0) / (p1 - p0) if p1 > p0 else 0
                    lut.append(round(c0[ch] + (c1[ch] - c0[ch]) * k)); break
    return Image.merge("RGB", (g, g, g)).point(lut)
```

### 6.6 `site/reader.js` (vanilla, < 4 KB, `defer`)

- **Settings** (font size, theme) are stored in `localStorage` key `maktaba:prefs` and applied on load.
- **Reading position**: store the last `.pg` id scrolled past, per book, in `maktaba:pos:<slug>` (throttled to one write per second). On load, if a position is saved and the URL has no hash, show a small chip "تابع من ص N" that scrolls there when clicked. Do not auto-jump.
- **Progress bar** width = scrollY / (scrollHeight − innerHeight).
- **Home page search** filter.
- **Wrap every `localStorage` access in try/catch.** The page must work with storage blocked.

### 6.7 Other build outputs

- `_site/library.json`: an array of all `meta.json` objects plus a `url` field. This is the machine-readable catalog.
- `_site/books/<slug>/book.md`: all pages concatenated with `<!-- page N -->` separators.
- `_site/books/<slug>/plate.jpg`.
- `_site/about.html`: one short page explaining what the library is and how texts are produced (OCR by Nuqta, may contain errors, corrections welcome via GitHub), in the same masthead/footer.
- Copy `site/style.css` and `site/reader.js` to `_site/assets/` with a `?v=<short content hash>` query string in the links.
- All internal links MUST be prefixed with `--base-url`, so the site works at `https://<user>.github.io/<repo>/`.
- `<title>`: "<book title> — مكتبة". Add `<meta name="description">`, Open Graph title/description/image (the plate), and `<link rel="icon">` as an inline SVG data URI of a forest square with a chalk "م".

Budget: HTML + CSS + JS for a book page, excluding fonts and images, MUST be under 60 KB plus the book text itself.

### 6.8 Visual QA loop (mandatory after every change to templates, CSS or JS)

Design quality is judged by eye against the reference, not by "the code looks right". Write `scripts/qa.mjs` (Node + the pre-installed Playwright; no new npm packages) and run it after every design change.

**What `qa.mjs` does:**

1. Serve `_site/` (e.g. `python -m http.server 8765 -d _site` started by the script).
2. Load the pages with `waitUntil: 'networkidle'` and wait for `document.fonts.ready`, then take full-page screenshots:
   - **pages:** the home page and the sample book page;
   - **viewports:** 1440×900 and 390×844 (use Playwright's `devices['iPhone 13']` for the phone);
   - **themes:** chalk (default) and night;
   - **book page, in addition:** a 1440-wide viewport screenshot scrolled to `#p5`.
3. Save the screenshots to `design/qa/<page>-<width>-<theme>.png`.
4. Build `design/qa/compare-home.jpg` with Pillow: the reference `design/png/05-cultural-index.jpg` on the left and the top 1460px of `home-1440-chalk.png` on the right, at the same scale.
5. Fail loudly (exit 1) if:
   - any page has console errors;
   - `document.fonts` does not report Noto Naskh Arabic and Inter Tight as `loaded`;
   - at 390px, `document.documentElement.scrollWidth > 390`;
   - any colour used in the computed styles of visible elements is outside the token set. Walk all elements and collect `color`, `background-color` and `border-*-color`, ignoring `transparent` and the allowed `rgba(42,58,51,α)`.

**Then look at the images yourself.** Open `design/qa/compare-home.jpg` and each phone screenshot, and answer every item below with PASS or FAIL in `design/qa/CHECKLIST.md`, one line each with a short note. Commit the screenshots and the checklist with the change. **Any FAIL MUST be fixed before moving on.** Do not mark PASS without having looked at the image.

1. The home spread reads as an open book: two pages, gutter shadow, soft drop shadow, chalk surface on paper background.
2. The pull-quote is large green Naskh with alternating bold/regular clauses, beside a thin green vertical rule.
3. There is generous empty space under the quote, as in the reference.
4. The thin "001–NNN" numerals with a vertical rule sit top-left of the plate page.
5. The plate is a green duotone with 2 annotation callouts (line + dot + chip), plus a caption under it.
6. The index band is sage, with big numerals over hairlines; the titles are Naskh 700 and the thumbnails are toned plates.
7. The masthead is small and quiet, not a big hero banner.
8. Only token colours are present; no stray blue links, grey boxes or default focus rings without styling. Focus rings: `outline: 2px solid var(--ink); outline-offset: 2px`.
9. No rounded corners or card shadows anywhere except the spread.
10. The book page has the margin column with page markers on desktop and inline chips on phone.
11. Reading text is Naskh, justified, line-height 2, about 38rem wide, comfortable to read.
12. The contents list has numbers, dotted leaders and page numbers.
13. Night theme: same layout, token night colours, plates still visible, text contrast OK.
14. Phone: the spread stacks quote-first, the callouts survive, nothing is cut off, there is no horizontal scroll, and every tap target is ≥ 44px.
15. Side by side with the reference, a stranger would say they are the same design.

If you are unsure whether something matches, measure the reference: open `design/boards/05-cultural-index.html` in Playwright and compare `getComputedStyle` values against your page's.

---

## 7. Implementation order (do these in sequence and commit after each)

1. Scaffold the layout (§2), `.gitignore` and `requirements-ocr.txt`.
2. `fetch` + `plan`. Test all of the following, not just archive.org:
   - the sample URL: expect slug `aaskzad-0196844`, 80 pages, and the title/author from §4.2;
   - the same PDF as a **local file** renamed `download.pdf`: expect a `book-<sha8>` slug, the title from the PDF metadata or the fallback, and `needs_review: true`. Because the sha1 matches, it should also be detected as a duplicate of the first fetch; run it in a fresh `library/` to see the non-duplicate path;
   - a generated PDF (make one with Pillow: two pages of Arabic text rendered with any font, `Image.save("t.pdf", save_all=True)`) named `كتاب_تجربة -- مؤلف تجريبي.pdf`: expect the title `كتاب تجربة` and the author `مؤلف تجريبي` from the file name;
   - a URL that returns HTML (e.g. `https://example.com/`): expect a clear "not a PDF" error, the other sources still processed, and exit code 0 if any source succeeded.
3. `ocr`. Test locally on **pages 1–6 only** (≈3 min):
   - `pip install -r requirements-ocr.txt`.
   - Confirm page 5 starts with `# مقدمة` then `## أصل و…`.
   - Confirm page 6 contains `ﷺ`.
   - Confirm page 4 (blank) is empty.
4. `finalize` + plates (§6.5).
5. `build`, with CSS and JS. First open `design/png/05-cultural-index.jpg` and read §6.0. Build the site from the 6-page partial book, then run the visual QA loop (§6.8) and the checks in §9.3. Iterate until every checklist item passes, and commit the QA screenshots and checklist. Only then go further.
6. Both workflows.
7. Push to GitHub. In repo Settings → Pages → Source, select **GitHub Actions**. Actions → "Convert book" → Run workflow with the sample URL. Expect roughly 10–25 minutes: 10 shards of 8 pages, plus ~3 min of setup (runner speed varies).
8. Confirm the live site (§9.4). Write the README (§8).

Do not run the full 80-page OCR locally; let Actions do it.

---

## 8. README.md (short, for a non-engineer)

Cover:

- What the site is.
- **How to add a book**, three ways:
  - Actions → Convert book → Run workflow → paste a PDF link;
  - upload a PDF into `inbox/` in the GitHub web UI;
  - add a `.txt` file to `inbox/` with one link per line.
- How long it takes (about 15 min for 80 pages).
- How to fix a typo: edit `library/<slug>/pages/NNNN.md` in the GitHub UI and commit; the site rebuilds automatically.
- Links can come from any site. Google Drive, Dropbox and OneDrive share links are converted automatically. If a link opens a web page instead of downloading a PDF, the run says so in its summary.
- To give a title and author with a link, write the `.txt` line as `URL | title | author`.
- Books whose title was guessed have `"needs_review": true` in `meta.json`. To list them, search the repo for `needs_review": true`.
- How to change the title or author (edit `meta.json`, then set `needs_review` to `false`) or the plate (set `"plate": "hall.jpg"`).
- Limits:
  - GitHub's web upload is capped at 25 MB; use a link for bigger books;
  - Actions minutes are free for public repos;
  - OCR accuracy is ~95–99% on clean print, lower on poor scans.

---

## 9. Acceptance checks (all MUST pass; report each result)

### 9.1 Pipeline

- `python scripts/maktaba.py fetch --source "<sample url>" --work work` prints slug `aaskzad-0196844` and `pages: 80`.
- `plan` with defaults prints 10 shards of 8 pages each for the 80-page sample.
- After the Actions run: `library/aaskzad-0196844/pages/` has exactly 80 files, and `meta.json` is valid JSON with title and author set.
- The `inbox/` flow works: upload any small Arabic PDF that is **not** from archive.org to `inbox/`, under an unhelpful name like `scan_001.pdf`. It is converted, removed from `inbox/`, present in the `sources` release, and gets a sensible title from the PDF metadata or OCR, with `needs_review: true`.
- The `.txt` flow works with a non-archive.org direct PDF link written as `URL | title | author`. The given title and author are used.

### 9.2 OCR quality spot-check

- Page 5 contains `مقدمة`, `النكتة` and `الضحك ليس اختراعًا حديثًا`.
- No page file contains `<think>`.

### 9.3 Site (check locally with `python -m http.server -d _site`, using Playwright with the pre-installed Chromium)

- The home page and the sample book page load with no console errors.
- Screenshots at 1440×900 and 390×844, in light and night themes:
  - text is rendered in Noto Naskh Arabic, not a fallback font;
  - no horizontal scroll at 390 px (`document.documentElement.scrollWidth <= 390`);
  - page markers sit in the left margin on desktop and are inline chips on mobile.
- `#p5` exists and is reachable from the contents.
- Font size and theme buttons work and persist after reload.
- Size check: `book page HTML − book text + style.css + reader.js` < 60 KB.
- `node scripts/qa.mjs` exits 0, and `design/qa/CHECKLIST.md` shows 15/15 PASS for the final build. The build here is the full 80-page book, after the Actions run.

### 9.4 Live

- `https://<user>.github.io/<repo>/` shows the catalog with the sample book.
- The book page renders, and all links (source, PDF, Markdown download, contents) resolve.

---

## 10. Pitfalls already discovered (read twice)

- `torchvision` is missing → processor import error. Install it from the CPU index.
- Pass `enable_thinking=False` to `apply_chat_template`; otherwise the model may emit `<think>`.
- Use small images and the model misreads letters. Keep ~2.4 MP.
- Pushes made with `GITHUB_TOKEN` don't trigger workflows. Call `pages.yml` via `workflow_call`.
- In `pages.yml`, check out the default branch, not `github.sha`. Otherwise a deploy triggered right after the commit builds the old tree.
- **Don't over-fit to archive.org.** It is one optional enrichment. Most books arrive as plain links from other hosts or as direct uploads with useless file names. The pipeline MUST work fully without archive.org.
- Share links (Google Drive, Dropbox, OneDrive) usually return an HTML page, not the PDF. Rewrite them (§4.2), and always check for the `%PDF-` header.
- When archive.org *is* the source, its `title` field is messy (`Book … [0196844] --- author (مؤلف)`). Prefer `subject`.
- Arabic text in `writing-mode`, letter-spacing or `text-transform` breaks letter joining. Never letter-space Arabic. Only Latin labels may be letter-spaced.
- Do not commit PDFs, model weights or `_site/`.
- Free GitHub runners have 4 vCPUs and 16 GB RAM, and a job may run at most 6 h. Shards of 20 pages take ~10 min each.

---

## 11. As built: where the implementation departs from this brief, and why

Everything above was implemented. These are the deliberate differences, each found by running the real thing. Keep them unless you have a measured reason.

**OCR**

- `render()` renders at ≥ 300 dpi and Lanczos-downsamples to 2.4 MP (§4.3). The brief's original direct render turned «النكتة» into «النكة» (4 of 4 occurrences on page 5). Measured on the same page and model: direct = 0 correct, hi-res + Lanczos = 4 correct.
- OCR cleanup also strips the model's image placeholders (`<img>image here</img>`, emitted for logos). `build` strips them again, so already-committed pages are cleaned too.
- Known remaining OCR slip on the sample: page 5's sub-heading reads «وأصميتها» instead of «وأهميتها» (decorative heading font). Fix it by editing `library/aaskzad-0196844/pages/0005.md`, which is the documented correction workflow.

**Metadata (`fetch`)**

- A PDF `Title` that equals the file name is treated as machine-generated and ignored (Word, scanners and Pillow all write the file stem into it). Without this, `كتاب_تجربة -- مؤلف تجريبي.pdf` never reached the file-name rule that splits title and author.
- Rule 5 (title from OCR) skips `#` subtitle lines when looking for the author.
- `fetch` also accepts `--inbox DIR` (every PDF and every `.txt` link line) and several `--source` flags. A failed source never fails the run unless all sources fail.
- Extra subcommand `inbox-cleanup`: removes processed inbox files and `.txt` lines (failed lines stay for retry) and points uploaded PDFs at the `sources` release.
- `meta.json` may carry an optional `"tags": ["…"]` list, shown as lilac chips on the featured book. (The reference design has one; the build never invents tags.)

**Site**

- Home: the masthead sits inside the spread's right page, as in the reference image, not above the spread.
- Small (12 px) labels use `--ink-deep`, not `--ink`: `--ink` on chalk is 3.7 : 1 (fails AA), `--ink-deep` is 4.7 : 1.
- `--naskh` falls back to Inter Tight before `serif`, so Latin runs inside Arabic text (publisher addresses) don't render in a heavy default serif.
- Pull-quote: taken only from real prose (≥ 150 chars, ≥ 85% Arabic letters, < 1% digits, no `<>`); without this the first picks were a publisher address and a table of contents. It alternates bold/regular by clause, or by word groups when there are fewer than 4 «،» clauses, matching the reference. With no prose it shows the title.
- Runs of page markers over blank pages merge into one label («ص ٤–٥»); every `#pN` anchor still exists.
- `.pg:target { outline: none }`: jumping to `#pN` focuses the marker, and Chromium drew a large ring around it.
- Page-1 plates and thumbnails are anchored near the top (`object-position`) so the title isn't cropped out.
- The annotation dot is an inline SVG circle, so the "no border-radius anywhere" rule holds literally.
- A book with only blank/very short pages shows its title as the "quote".

**Workflows**

- `pages.yml` uses `cancel-in-progress: false` (GitHub's recommendation: cancelling a running Pages deploy can leave it half-done; a newer request queues instead) and picks the base URL itself: `*.github.io` repositories use `/`, otherwise `/<repo>/`, and a repository variable `PAGES_BASE_URL` overrides both.
- The OCR job installs torch/torchvision from the CPU index first. In a clean environment `pip install -r requirements-ocr.txt` already resolves to `+cpu` wheels, but this guards against that changing.
- Validated with `actionlint` + `shellcheck` (clean), and the whole job sequence was dry-run locally: inbox → fetch → plan → real OCR per shard → merge → finalize → inbox-cleanup → commit message → summary.

**QA**

- `qa.mjs` writes JPEG (quality 80) instead of PNG, so committing each run stays small (3.4 MB per run instead of 9.6 MB). Build the site with `--base-url /` for QA.
- The Playwright browser must bypass the sandbox HTTPS proxy for `127.0.0.1` but keep it for Google Fonts; `qa.mjs` does this.

**Shard size (changed after the first real run):** the plan step now defaults to 8 pages per shard and at most 20 shards (GitHub's free plan runs 20 jobs at once), so a slow runner delays 8 pages, not 20. The sample splits into 10 shards. A 300-page book gets 20 shards of 15.

**Covers (decided by the product owner):** every book gets a curated Damascus photo as its image, chosen from the book's id (`build --covers photo`, now the default), on the home spread, the book page and the catalogue thumbnail, which carries the title and author on a solid band (§6.2). The page-1 scan stays in `library/<book>/plate.jpg` and can be used with `--covers page`. `"plate": "<file>"` in a book's `meta.json` overrides the automatic choice. With only three auto photos (`hall`, `colonnade`, `fountain`) photos repeat once a library has more than three books; add more plates to `site/plates/` and to `AUTO_PHOTOS` in `maktaba.py` to widen the pool.

**Found by the first real GitHub run** (the local dry-run could not have found these):

- `.gitignore` entries for scratch folders MUST be anchored (`/pages/`, `/work/`, `/_site/`). An unanchored `pages/` also matches `library/<book>/pages/`, and the workflow's `git add` then commits a book with no text and no error.
- The live address uses the repository name exactly as written, and the path is case-sensitive: `https://<user>.github.io/<Repo-Name>/`. Take it from the deploy job's `page_url` output, never type it from memory.
- Repository Settings → Pages → Source must be **GitHub Actions** (not "Deploy from a branch"), otherwise `deploy-pages` fails with `Creating Pages deployment failed: Not Found`.
- OCR speed varies a lot between GitHub's shared runners: the same 20 pages took 25, 38 and 79 minutes on three runners, and a book finishes when its slowest shard does. A shard's output is uploaded only when it finishes. If waiting matters, lower `--pages-per-shard` (the plan step) so a slow runner delays fewer pages. A failed shard can be re-run alone ("Re-run failed jobs"); finished shards' artifacts are reused.
- Private repositories get smaller runners and a 2,000-minute monthly allowance; a public repository has neither limit.
