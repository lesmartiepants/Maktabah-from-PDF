# Visual QA checklist (BUILD_BRIEF.md §6.8)

**Build under test:** the **full 80-page sample book** (`aaskzad-0196844`), OCR'd by the Convert workflow on GitHub, default page-1 plate. The earlier 6-page development run is superseded; its notes are kept below under "Deviations".

**Mechanical checks** (`node scripts/qa.mjs`): 12 runs (home, about, book × 1440 / 390 × chalk / night): **0 failures**.

- no console errors or failed requests
- Noto Naskh Arabic and Inter Tight both loaded
- no horizontal scroll at 390 px
- every colour in the computed styles is a token
- no rounded corners
- all phone tap targets ≥ 44 px
- book page overhead (HTML − text + CSS + JS) = 27 KB, under the 60 KB budget (full book: 102 KB HTML, of which 90 KB is the book's text)

Images were looked at one by one: `compare-home.jpg`, `home-*`, `book-*`, `book-p5-*`, plus `live-home-1440.jpg` and `live-book-p6-night.jpg`, which are screenshots of the **deployed** site (https://lesmartiepants.github.io/Maktabah-from-PDF/).

| # | Item | Result | Note |
|---|---|---|---|
| 1 | Home spread reads as an open book | PASS | Two chalk pages on paper, gutter shadow, soft drop shadow. Also holds in night. |
| 2 | Pull-quote: large green Naskh, alternating bold/regular, thin green rule | PASS | Matches the reference rhythm («الضحك» bold · «ليس اختراعًا حديثًا» regular · «ولكنه قديم قِدَمِ الخليقة» bold …). |
| 3 | Generous empty space under the quote | PASS | Same empty block between the attribution and the button as in the reference. |
| 4 | Thin "001–NNN" numerals with a vertical rule, top-left of the plate page | PASS | 72 px / weight 300, with the 1.5 px rule. |
| 5 | Green duotone plate with 2 annotation callouts and a caption | PASS | Chip + 1 px line + 7 px dot (callout 1), dot + vertical line + chip on the bottom edge (callout 2). On page-1 plates both callouts are repositioned so they no longer cut through the printed title or the publisher mark (looked at on desktop and phone). |
| 6 | Index band: sage, big numerals over hairlines, toned thumbnails with the title and author on a solid label band | PASS | Title and author are printed on a solid forest band over the bottom of the thumbnail (contrast ≥ 7:1, checked by `qa.mjs`). Stress-tested over pure white, pure black, noise and a band-coloured image, with a very long title (clamps at 3 lines), and with no author: `thumbnail-labels-worst-cases-*.jpg`. Also verified on phone and in the night theme. |
| 7 | Masthead small and quiet | PASS | 22 px name, 13 px subtitle and nav, one forest hairline. |
| 8 | Only token colours; no stray blue links, grey boxes or unstyled focus rings | PASS | Palette audit is automated. Focus ring was looked at: 2 px `--ink`, 2 px offset. |
| 9 | No rounded corners or card shadows except the spread | PASS | Automated radius audit. The annotation dots are SVG circles, not CSS radius. |
| 10 | Book page: margin column with page markers on desktop, inline chips on phone | PASS | A blank page's marker merges with the next («ص ٤–٥»), and `#p4` still resolves. A paragraph unfinished at a page break is joined, with the marker inline at the join. |
| 11 | Reading text: Naskh, justified, line-height 2, ~38 rem | PASS | Looked at `book-p5-1440-chalk.jpg`. ﷺ renders. |
| 12 | Contents list: numbers, dotted leaders, page numbers | PASS | 19 entries from the real book, two columns on desktop, one on phone. |
| 13 | Night theme: same layout, token night colours, plates visible, contrast OK | PASS | Home and book pages. |
| 14 | Phone: spread stacks quote-first, callouts survive, nothing cut off, no h-scroll, taps ≥ 44 px | PASS | Callouts shrink but stay. Automated tap-target and overflow checks pass. |
| 15 | Side by side with the reference, a stranger would say it is the same design | PASS | Layout, type, rules, numerals and plate treatment match. Every book now gets a curated Damascus photo (chosen from its id), so the home spread matches the reference's treatment. |

## Deviations from the reference or brief, found by looking

- Small labels (12 px) use `--ink-deep` instead of `--ink`: `--ink` on chalk is 3.7 : 1, which fails WCAG AA for small text; `--ink-deep` is 4.7 : 1. The visual difference is not noticeable.
- The home masthead sits **inside** the spread's right page (as in the reference image) rather than above it (as §6.2's list order reads). On the book and about pages it is a plain top bar.
- The pull-quote alternates bold/regular by word groups when the quote has too few «،» clauses; the brief's clause rule would have made it all bold.
- A quote is only taken from real prose (long, almost purely Arabic, almost no digits). Without that, the first quote the build picked was the publisher's address stamp, then the table of contents.
- `<img>image here</img>` placeholders that the OCR model emits for logos are stripped (OCR cleanup and build).
- Pages are rendered at ≥ 300 dpi and Lanczos-downsampled to 2.4 MP. Direct pdfium downscaling turned «النكتة» into «النكة» in every occurrence.
- Screenshots are JPEG (quality 80), not PNG, so that committing every QA run keeps the repo small.

## Found only by deploying the real thing

- `.gitignore` had an unanchored `pages/`, which also matched `library/<book>/pages/`. The Convert workflow's `git add` skipped all 80 page files without any error, so the first deploy contained a book with no text. Fixed by anchoring the entry (`/pages/`).
- The live address is case-sensitive: `https://lesmartiepants.github.io/Maktabah-from-PDF/` (the repository's name as written). The all-lowercase form returns 404.
- On page-1 plates the callout chip overlapped the printed title; fixed with `.plate.page .co-1` (home) and `.b-plate .plate.page .co-1` (book page).
