# Visual QA checklist (BUILD_BRIEF.md §6.8)

**Build under test:** development build, 6-page stand-in of the sample book (`aaskzad-0196844`, OCR of pages 1–6), plate set to `colonnade.jpg`, tag «فكاهة». This will be re-run against the full 80-page book after the first Actions run (see the final entry at the bottom).

**Mechanical checks** (`node scripts/qa.mjs`): 12 runs (home, about, book × 1440 / 390 × chalk / night): **0 failures**.

- no console errors or failed requests
- Noto Naskh Arabic and Inter Tight both loaded
- no horizontal scroll at 390 px
- every colour in the computed styles is a token
- no rounded corners
- all phone tap targets ≥ 44 px
- book page overhead (HTML − text + CSS + JS) = 22 KB, under the 60 KB budget

Images were looked at one by one: `compare-home.jpg`, `home-*`, `book-*`, `book-p5-*`, `home-1440-four-books.jpg`.

| # | Item | Result | Note |
|---|---|---|---|
| 1 | Home spread reads as an open book | PASS | Two chalk pages on paper, gutter shadow, soft drop shadow. Also holds in night. |
| 2 | Pull-quote: large green Naskh, alternating bold/regular, thin green rule | PASS | Matches the reference rhythm («الضحك» bold · «ليس اختراعًا حديثًا» regular · «ولكنه قديم قِدَمِ الخليقة» bold …). |
| 3 | Generous empty space under the quote | PASS | Same empty block between the attribution and the button as in the reference. |
| 4 | Thin "001–NNN" numerals with a vertical rule, top-left of the plate page | PASS | 72 px / weight 300, with the 1.5 px rule. |
| 5 | Green duotone plate with 2 annotation callouts and a caption | PASS | Chip + 1 px line + 7 px dot (callout 1), dot + vertical line + chip on the bottom edge (callout 2). |
| 6 | Index band: sage, big numerals over hairlines, Naskh 700 titles, toned thumbnails | PASS | Verified with 4 books (`home-1440-four-books.jpg`): numbering ١–٤ is stable by date, and the cyanotype plate works. Page-1 plates are anchored at the top. |
| 7 | Masthead small and quiet | PASS | 22 px name, 13 px subtitle and nav, one forest hairline. |
| 8 | Only token colours; no stray blue links, grey boxes or unstyled focus rings | PASS | Palette audit is automated. Focus ring was looked at: 2 px `--ink`, 2 px offset. |
| 9 | No rounded corners or card shadows except the spread | PASS | Automated radius audit. The annotation dots are SVG circles, not CSS radius. |
| 10 | Book page: margin column with page markers on desktop, inline chips on phone | PASS | A blank page's marker merges with the next («ص ٤–٥»), and `#p4` still resolves. A paragraph unfinished at a page break is joined, with the marker inline at the join. |
| 11 | Reading text: Naskh, justified, line-height 2, ~38 rem | PASS | Looked at `book-p5-1440-chalk.jpg`. ﷺ renders. |
| 12 | Contents list: numbers, dotted leaders, page numbers | PASS | Checked at native resolution. |
| 13 | Night theme: same layout, token night colours, plates visible, contrast OK | PASS | Home and book pages. |
| 14 | Phone: spread stacks quote-first, callouts survive, nothing cut off, no h-scroll, taps ≥ 44 px | PASS | Callouts shrink but stay. Automated tap-target and overflow checks pass. |
| 15 | Side by side with the reference, a stranger would say it is the same design | PASS | Layout, type, rules, numerals and plate treatment match. The photographs differ (reference: wooden interior; ours: courtyard), which is intended. |

## Deviations from the reference or brief, found by looking

- Small labels (12 px) use `--ink-deep` instead of `--ink`: `--ink` on chalk is 3.7 : 1, which fails WCAG AA for small text; `--ink-deep` is 4.7 : 1. The visual difference is not noticeable.
- The home masthead sits **inside** the spread's right page (as in the reference image) rather than above it (as §6.2's list order reads). On the book and about pages it is a plain top bar.
- The pull-quote alternates bold/regular by word groups when the quote has too few «،» clauses; the brief's clause rule would have made it all bold.
- A quote is only taken from real prose (long, almost purely Arabic, almost no digits). Without that, the first quote the build picked was the publisher's address stamp, then the table of contents.
- `<img>image here</img>` placeholders that the OCR model emits for logos are stripped (OCR cleanup and build).
- Pages are rendered at ≥ 300 dpi and Lanczos-downsampled to 2.4 MP. Direct pdfium downscaling turned «النكتة» into «النكة» in every occurrence.
- Screenshots are JPEG (quality 80), not PNG, so that committing every QA run keeps the repo small.
