#!/usr/bin/env python3
"""Maktaba: scanned Arabic PDFs -> OCR'd Markdown -> static site.

Subcommands (see BUILD_BRIEF.md section 4):
  fetch          download / copy PDFs into work/<slug>/ and resolve title + author
  plan           print the GitHub Actions OCR matrix as JSON
  ocr            OCR a page range with Nuqta-Arabic-OCR-0.8B (needs requirements-ocr.txt)
  finalize       turn OCR pages into library/<slug>/
  inbox-cleanup  after a successful run: tidy inbox/, point uploads at the sources release
  build          write the static site (standard library + Pillow only)
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import html
import json
import math
import os
import re
import shutil
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 Maktaba/1.0")
MAX_BYTES = 500 * 1024 * 1024
GENERIC_NAMES = {"download", "file", "document", "book", "scan"}
UNTITLED = "كتاب بلا عنوان"
OCR_REPO = "SalahALHaismawi/Nuqta-Arabic-OCR-0.8B"
OCR_PROMPT = ("Convert this document to Markdown: headings, paragraphs, lists and tables in reading order. "
              "Include only the diacritics visible in the image.")
OCR_TARGET_PX = 2_400_000
GREEN = [(0, "#1E4D3A"), (0.45, "#3E9068"), (1, "#F4F3EE")]
CYAN = [(0, "#132F6E"), (0.5, "#2D57A8"), (1, "#EEF1F7")]


def log(*a):
    print(*a, file=sys.stderr, flush=True)


def today():
    return dt.datetime.now(dt.timezone.utc).date().isoformat()


def step_summary(text: str):
    path = os.environ.get("GITHUB_STEP_SUMMARY")
    if path:
        with open(path, "a", encoding="utf-8") as f:
            f.write(text + "\n")


# --------------------------------------------------------------------------- text cleaning

_PAREN_TAIL = re.compile(r"\s*[\(（][^)）]*[\)）]\s*$")


def clean_value(s) -> str:
    """Cleanup applied to every title / author value (brief 4.2)."""
    if not s:
        return ""
    s = unicodedata.normalize("NFC", str(s))
    s = re.sub(r"\s+", " ", s).strip()
    for w in ("(مؤلف)", "(مترجم)", "(محقق)"):
        s = s.replace(w, "")
    while True:
        n = _PAREN_TAIL.sub("", s)
        if n == s:
            break
        s = n
    s = re.sub(r"\s+", " ", s).strip(" \t-–—_.,،:;|/\\\"'«»")
    return s


def parse_filename(name: str):
    """(title, author) guessed from a file name (rule 4)."""
    s = re.sub(r"\.pdf$", "", name, flags=re.I)
    s = s.replace("_", " ")
    s = re.sub(r"^\s*Book\s+", "", s, flags=re.I)
    s = re.sub(r"\[[^\]]*\]|\{[^}]*\}", " ", s)
    title, author = s, ""
    for sep in ("---", " -- "):
        if sep in s:
            title, author = s.split(sep, 1)
            break
    else:
        if s.count(" - ") == 1:
            title, author = s.split(" - ", 1)
    return clean_value(title), clean_value(author)


def bad_title(t: str) -> bool:
    """True for names like 0196844, download, scan_001, a UUID, or under 3 letters."""
    if not t:
        return True
    if sum(c.isalpha() for c in t) < 3:
        return True
    alnum = [c for c in t if c.isalnum()]
    if alnum and sum(c.isdigit() for c in alnum) / len(alnum) > 0.5:
        return True
    compact = t.replace(" ", "")
    if re.fullmatch(r"[0-9a-fA-F-]{8,}", compact):
        return True
    if t.strip().lower() in GENERIC_NAMES:
        return True
    if re.fullmatch(r"(scan|img|image|doc|document|file|download|page|book)[ \d-]*", t.strip(), re.I):
        return True
    return False


def bad_pdf_meta(v: str) -> bool:
    if not v or not v.strip():
        return True
    v = v.strip()
    if re.match(r"^(untitled|microsoft word|document|scan|img|page)", v, re.I):
        return True
    if re.search(r"\.(pdf|docx?|jpe?g|png|tiff?|txt|indd|ai)$", v, re.I):
        return True
    if not any(c.isalpha() for c in v):
        return True
    return False


def make_slug_from_name(name: str, sha1: str) -> str:
    stem = re.sub(r"\.pdf$", "", name, flags=re.I)
    words = re.findall(r"[A-Za-z0-9]+", stem)
    slug = "-".join(w.lower() for w in words)[:40].strip("-")
    letters = sum(c.isalpha() for c in slug)
    if letters < 4 or bad_title(stem.replace("_", " ")) or slug in GENERIC_NAMES or re.fullmatch(r"(scan|img|image|doc|document|file|download|book|page)[-\d]*", slug):
        return "book-" + sha1[:8]
    return slug


# --------------------------------------------------------------------------- URLs

def quote_url(u: str) -> str:
    p = urllib.parse.urlsplit(u)
    path = urllib.parse.quote(p.path, safe="/%:@!$&'()*+,;=~-._")
    query = urllib.parse.quote(p.query, safe="=&%:@!$'()*+,;/?~-._")
    netloc = p.netloc if p.netloc.isascii() else p.netloc.encode("idna").decode()
    return urllib.parse.urlunsplit((p.scheme, netloc, path, query, p.fragment))


def _with_query(u: str, key: str, val: str) -> str:
    p = urllib.parse.urlsplit(u)
    q = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True) if k != key]
    q.append((key, val))
    return urllib.parse.urlunsplit(p._replace(query=urllib.parse.urlencode(q)))


def rewrite_url(u: str) -> str:
    """Turn well-known share links into direct downloads (brief 4.2)."""
    p = urllib.parse.urlsplit(u)
    host = p.netloc.lower()
    if host.endswith("drive.google.com"):
        m = re.search(r"/file/d/([^/]+)", p.path)
        fid = m.group(1) if m else dict(urllib.parse.parse_qsl(p.query)).get("id")
        if fid:
            return f"https://drive.usercontent.google.com/download?id={fid}&export=download&confirm=t"
    if host.endswith("dropbox.com"):
        return _with_query(u, "dl", "1")
    if host.endswith(("1drv.ms", "onedrive.live.com", "sharepoint.com")):
        return _with_query(u, "download", "1")
    if host == "github.com":
        m = re.match(r"^/([^/]+)/([^/]+)/blob/([^/]+)/(.+)$", p.path)
        if m:
            return f"https://raw.githubusercontent.com/{m.group(1)}/{m.group(2)}/{m.group(3)}/{m.group(4)}"
    return u


def archive_id(url: str):
    p = urllib.parse.urlsplit(url)
    if not p.netloc.lower().endswith("archive.org"):
        return None
    segs = [urllib.parse.unquote(s) for s in p.path.split("/") if s]
    for i, s in enumerate(segs):
        if s in ("items", "download", "details") and i + 1 < len(segs):
            return segs[i + 1]
    return None


def http_json(url: str, timeout=30):
    req = urllib.request.Request(quote_url(url), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


def archive_info(aid: str):
    """(title, author, first_pdf_name) from archive.org; all optional, never raises."""
    try:
        d = http_json("https://archive.org/metadata/" + urllib.parse.quote(aid))
    except Exception as e:  # noqa: BLE001 - enrichment must never sink a run
        log(f"  archive.org metadata unavailable ({e}); continuing without it")
        return "", "", None
    m = d.get("metadata", {}) or {}

    def first(v):
        if isinstance(v, list):
            v = v[0] if v else ""
        return v if isinstance(v, str) else ""

    title = first(m.get("subject")).strip()
    if not title:
        t, _ = parse_filename(first(m.get("title")))
        title = t
    author = clean_value(first(m.get("creator")))
    pdf = next((f["name"] for f in d.get("files", []) if f.get("name", "").lower().endswith(".pdf")), None)
    return clean_value(title), author, pdf


class SourceError(Exception):
    pass


def cd_filename(cd: str):
    m = re.search(r"filename\*\s*=\s*([^']*)'[^']*'([^;]+)", cd or "", re.I)
    if m:
        try:
            return urllib.parse.unquote(m.group(2), encoding=m.group(1) or "utf-8")
        except LookupError:
            return urllib.parse.unquote(m.group(2))
    m = re.search(r'filename\s*=\s*"?([^";]+)"?', cd or "", re.I)
    return m.group(1).strip() if m else None


def download(url: str, dest: Path):
    """Stream url to dest, enforcing the %PDF- header. Returns (final_url, filename_hint)."""
    req = urllib.request.Request(quote_url(url), headers={"User-Agent": UA, "Accept": "application/pdf,*/*;q=0.8"})
    try:
        r = urllib.request.urlopen(req, timeout=300)
    except urllib.error.HTTPError as e:
        raise SourceError(f"HTTP {e.code} for {url}") from e
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SourceError(f"could not download {url}: {e}") from e
    with r:
        ctype = r.headers.get("Content-Type", "unknown")
        hint = cd_filename(r.headers.get("Content-Disposition", ""))
        total, first = 0, True
        with open(dest, "wb") as f:
            while True:
                chunk = r.read(1 << 20)
                if first:
                    first = False
                    if not chunk.startswith(b"%PDF-"):
                        raise SourceError(
                            f"{url} gave {ctype}, not a PDF file. This link is probably a web page; "
                            "use the direct download link.")
                if not chunk:
                    break
                total += len(chunk)
                if total > MAX_BYTES:
                    raise SourceError(f"{url} is larger than 500 MB")
                f.write(chunk)
        return r.geturl(), hint


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def read_json(p: Path):
    return json.loads(p.read_text(encoding="utf-8"))


def write_json(p: Path, data):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


# --------------------------------------------------------------------------- fetch

def find_duplicate(sha1: str, library: Path, work: Path):
    for pattern in (library.glob("*/meta.json"), work.glob("*/meta.partial.json")):
        for mp in pattern:
            try:
                if read_json(mp).get("source", {}).get("sha1") == sha1:
                    return mp.parent.name
            except (OSError, ValueError):
                continue
    return None


def unique_slug(slug: str, library: Path, work: Path) -> str:
    cand, n = slug, 1
    while (library / cand).exists() or (work / cand).exists():
        n += 1
        cand = f"{slug}-{n}"
    return cand


def fetch_one(spec: dict, work: Path, library: Path):
    """Process one source. Returns a status string: 'ok:<slug>' or 'duplicate:<slug>'."""
    import pypdfium2 as pdfium  # imported lazily: only fetch/finalize/ocr need it

    src = spec["source"]
    work.mkdir(parents=True, exist_ok=True)
    tmp = work / f".tmp-{hashlib.sha1(src.encode()).hexdigest()[:8]}.pdf"
    is_url = re.match(r"^https?://", src, re.I) is not None
    name_hint, host, final_url, aid = None, None, None, None
    try:
        if is_url:
            aid = archive_id(src)
            candidates = []
            arch_title = arch_author = ""
            if aid:
                arch_title, arch_author, arch_pdf = archive_info(aid)
                if re.search(r"/details/", src):
                    if not arch_pdf:
                        raise SourceError(f"no PDF file listed for archive.org item {aid}")
                    src = f"https://archive.org/download/{urllib.parse.quote(aid)}/{urllib.parse.quote(arch_pdf)}"
                candidates.append(src)
                last = urllib.parse.unquote(urllib.parse.urlsplit(src).path.rsplit("/", 1)[-1])
                fb = f"https://archive.org/download/{urllib.parse.quote(aid)}/{urllib.parse.quote(last)}"
                if fb != src:
                    candidates.append(fb)
            else:
                candidates.append(rewrite_url(src))
            errors = []
            for cand in candidates:
                try:
                    final_url, hint = download(cand, tmp)
                    name_hint = hint
                    src_used = cand
                    break
                except SourceError as e:
                    errors.append(str(e))
            else:
                raise SourceError("; ".join(errors))
            if not name_hint:
                name_hint = urllib.parse.unquote(urllib.parse.urlsplit(src_used).path.rsplit("/", 1)[-1])
            net = urllib.parse.urlsplit(src).netloc.lower()
            host = "archive.org" if net.endswith("archive.org") else re.sub(r"^www\.", "", net)
            pdf_url = src_used
        else:
            p = Path(src)
            if not p.is_file():
                raise SourceError(f"file not found: {src}")
            with open(p, "rb") as f:
                if f.read(5) != b"%PDF-":
                    raise SourceError(f"{src} is not a PDF file")
            shutil.copyfile(p, tmp)
            name_hint = p.name
            pdf_url = None
            arch_title = arch_author = ""

        try:
            pdf = pdfium.PdfDocument(str(tmp))
            pages = len(pdf)
            meta = pdf.get_metadata_dict()
            pdf.close()
        except Exception as e:  # noqa: BLE001
            raise SourceError(f"{src} could not be opened as a PDF (encrypted or damaged?): {e}") from e
        if pages == 0:
            raise SourceError(f"{src} has no pages")

        sha1 = sha1_file(tmp)
        dup = find_duplicate(sha1, library, work)
        if dup:
            tmp.unlink(missing_ok=True)
            return f"duplicate:{dup}"

        # ---- title / author resolution (brief 4.2), per field, first non-empty wins
        pdf_title, pdf_author = clean_value(meta.get("Title")), clean_value(meta.get("Author"))

        def norm_name(s: str) -> str:
            return re.sub(r"[\s_]+", " ", re.sub(r"\.pdf$", "", s or "", flags=re.I)).strip().casefold()

        stem = norm_name(name_hint or "")
        # Many tools (Word, scanners, Pillow) write the file name into the Title field.
        # That is machine-generated, so it must not shadow the file-name rule below.
        if bad_pdf_meta(meta.get("Title") or "") or (stem and norm_name(meta.get("Title") or "") == stem):
            pdf_title = ""
        if bad_pdf_meta(meta.get("Author") or "") or (stem and norm_name(meta.get("Author") or "") == stem):
            pdf_author = ""
        fn_title, fn_author = parse_filename(name_hint or "")
        if bad_title(fn_title):
            fn_title = ""
        cands = [
            ("cli", clean_value(spec.get("title")), clean_value(spec.get("author"))),
            ("archive.org", arch_title, arch_author),
            ("pdf", pdf_title, pdf_author),
            ("filename", fn_title, fn_author),
        ]
        title = author = None
        tfrom = afrom = None
        for label, t, a in cands:
            if title is None and t:
                title, tfrom = t, label
            if author is None and a:
                author, afrom = a, label

        slug = (aid and re.sub(r"[^a-z0-9._-]+", "-", aid.lower()).strip("-")) or make_slug_from_name(name_hint or "", sha1)
        slug = unique_slug(slug, library, work)

        dest = work / slug
        dest.mkdir(parents=True)
        shutil.move(str(tmp), dest / "source.pdf")
        partial = {
            "slug": slug,
            "title": title, "title_from": tfrom,
            "author": author, "author_from": afrom,
            "pages": pages,
            "source": {
                "type": "url" if is_url else "upload",
                "url": spec["source"] if is_url else None,
                "host": host,
                "pdf_url": pdf_url,
                "sha1": sha1,
            },
            "origin": spec.get("origin"),
        }
        if aid:
            partial["source"]["archive_id"] = aid
        write_json(dest / "meta.partial.json", partial)
        return f"ok:{slug}"
    finally:
        tmp.unlink(missing_ok=True)


def inbox_sources(d: Path):
    out = []
    for f in sorted(d.glob("*.pdf")) + sorted(d.glob("*.PDF")):
        out.append({"source": str(f), "origin": {"file": str(f)}})
    for f in sorted(d.glob("*.txt")):
        for line in f.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if not s or s.startswith("#"):
                continue
            parts = [x.strip() for x in s.split("|")]
            out.append({
                "source": parts[0],
                "title": parts[1] if len(parts) > 1 and parts[1] else None,
                "author": parts[2] if len(parts) > 2 and parts[2] else None,
                "origin": {"file": str(f), "line": s},
            })
    return out


def cmd_fetch(a):
    work, library = Path(a.work), Path(a.library)
    specs = []
    for s in a.source or []:
        specs.append({"source": s, "title": a.title, "author": a.author, "origin": None})
    if a.inbox:
        specs += inbox_sources(Path(a.inbox))
    if not specs:
        log("nothing to fetch")
        return 0
    ok = fail = 0
    for spec in specs:
        log(f"fetch: {spec['source']}")
        try:
            status = fetch_one(spec, work, library)
        except SourceError as e:
            fail += 1
            log(f"  FAILED: {e}")
            step_summary(f"- ❌ `{spec['source']}`: {e}")
            continue
        kind, slug = status.split(":", 1)
        if kind == "duplicate":
            log(f"  skipped: identical PDF already in the library as '{slug}'")
            step_summary(f"- ⏭️ `{spec['source']}`: already in the library as `{slug}`")
            ok += 1
            continue
        pages = read_json(work / slug / "meta.partial.json")["pages"]
        ok += 1
        print(json.dumps({"slug": slug, "pages": pages}), flush=True)
        step_summary(f"- ✅ `{spec['source']}` → `{slug}` ({pages} pages)")
    if ok == 0 and fail > 0:
        return 1
    return 0


# --------------------------------------------------------------------------- plan

def cmd_plan(a):
    plan = []
    for mp in sorted(Path(a.work).glob("*/meta.partial.json")):
        m = read_json(mp)
        n = int(m["pages"])
        shards = max(1, min(a.max_shards, math.ceil(n / a.pages_per_shard)))
        base, rem = divmod(n, shards)
        first = 1
        for i in range(shards):
            size = base + (1 if i < rem else 0)
            plan.append({"slug": m["slug"], "first": first, "last": first + size - 1})
            first += size
    print(json.dumps(plan))
    return 0


# --------------------------------------------------------------------------- OCR

def strip_artifacts(t: str) -> str:
    """Remove the model's image placeholders, e.g. '<img>image here</img>' emitted for a logo."""
    t = re.sub(r"<img\b[^>\n]*>(?:[^\n<]{0,80}</img>)?", "", t, flags=re.I)
    return re.sub(r"</img>", "", t, flags=re.I)


def clean_ocr(t: str) -> str:
    """Brief 4.4: strip think blocks, image placeholders and code fences, collapse loops, tidy whitespace."""
    t = strip_artifacts(t)
    t = re.sub(r"<think>.*?</think>", "", t, flags=re.S)
    t = re.sub(r"</?think>", "", t)
    t = re.sub(r"^\s*```[A-Za-z]*\s*$", "", t, flags=re.M)
    lines = [ln.rstrip() for ln in t.split("\n")]
    out, i = [], 0
    while i < len(lines):
        j = i
        while j + 1 < len(lines) and lines[i].strip() and lines[j + 1] == lines[i]:
            j += 1
        run = j - i + 1
        out.extend([lines[i]] if run >= 3 else lines[i:j + 1])
        i = j + 1
    t = re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()
    return t + "\n" if t else ""


def render_page(pdf, i, target_px=OCR_TARGET_PX, grayscale=True):
    """Render page i (0-based) at about target_px pixels.

    Do NOT render straight at the target size: pdfium's direct downscale of a large scan aliases away
    the small dots of letters like ت (measured on the sample book: 'النكتة' came out as 'النكة' in
    every occurrence). Render at >= 300 dpi first, then Lanczos-downsample, which was the tested path.
    """
    from PIL import Image
    page = pdf[i]
    w, h = page.get_size()
    scale = math.sqrt(target_px / (w * h))
    hi = max(scale * 2, 300 / 72)
    hi = min(hi, math.sqrt(40_000_000 / (w * h)))        # cap memory on huge pages
    big = page.render(scale=hi, grayscale=grayscale).to_pil().convert("RGB")
    if hi <= scale:
        return big
    return big.resize((round(w * scale), round(h * scale)), Image.LANCZOS)


def is_blank(im) -> bool:
    from PIL import ImageOps
    g = ImageOps.grayscale(im)
    dark = sum(g.histogram()[:128])
    return dark / (g.width * g.height) < 0.002


def cmd_ocr(a):
    import pypdfium2 as pdfium
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    pdf = pdfium.PdfDocument(a.pdf)
    total = len(pdf)
    last = min(a.last, total)
    todo = [n for n in range(a.first, last + 1) if not (out / f"{n:04d}.md").exists()]
    log(f"OCR pages {a.first}-{last} of {total}; {len(todo)} to do")
    if not todo:
        return 0
    import torch
    from transformers import AutoModelForImageTextToText, AutoProcessor
    t0 = time.time()
    torch.set_num_threads(os.cpu_count() or 4)
    proc = AutoProcessor.from_pretrained(OCR_REPO)
    model = AutoModelForImageTextToText.from_pretrained(OCR_REPO, dtype=torch.bfloat16)
    model.eval()
    log(f"model loaded in {time.time() - t0:.1f}s")
    for n in todo:
        t1 = time.time()
        im = render_page(pdf, n - 1)
        if is_blank(im):
            text = ""
        else:
            msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": OCR_PROMPT}]}]
            inp = proc.apply_chat_template(msgs, add_generation_prompt=True, tokenize=True, return_dict=True,
                                           return_tensors="pt", enable_thinking=False)
            with torch.inference_mode():
                gen = model.generate(**inp, max_new_tokens=4096, do_sample=False)
            text = clean_ocr(proc.decode(gen[0, inp["input_ids"].shape[1]:], skip_special_tokens=True))
        (out / f"{n:04d}.md").write_text(text, encoding="utf-8")
        log(f"page {n}/{total}  {time.time() - t1:.1f}s  {len(text)} chars")
    return 0


# --------------------------------------------------------------------------- plates

def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def tone(im, stops):
    from PIL import Image, ImageOps
    g = ImageOps.autocontrast(im.convert("L"), cutoff=1)
    stops = [(p, hexrgb(c)) for p, c in stops]
    lut = []
    for ch in range(3):
        for v in range(256):
            t = v / 255
            for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
                if p0 <= t <= p1:
                    k = (t - p0) / (p1 - p0) if p1 > p0 else 0
                    lut.append(round(c0[ch] + (c1[ch] - c0[ch]) * k))
                    break
    return Image.merge("RGB", (g, g, g)).point(lut)


def make_plate(source_pdf: Path, dest: Path, sha1: str, plates_dir: Path):
    """Green duotone of page 1 (600px wide). If page 1 is blank, fall back to a curated plate."""
    import pypdfium2 as pdfium
    from PIL import Image
    pdf = pdfium.PdfDocument(str(source_pdf))
    im = render_page(pdf, 0, target_px=1_200_000)
    pdf.close()
    if is_blank(im):
        choices = sorted(p for p in plates_dir.glob("*.jpg") if p.stem != "manuscript")
        if choices:
            shutil.copyfile(choices[int(sha1[:4], 16) % len(choices)], dest)
            return
    t = tone(im, GREEN)
    t.thumbnail((600, 4000), Image.LANCZOS)
    t.save(dest, "JPEG", quality=80, optimize=True, progressive=True)


# --------------------------------------------------------------------------- finalize

def title_from_ocr(pages_dir: Path):
    """Rule 5: first heading on pages 1-3, else longest short line on page 1."""
    texts = []
    for n in (1, 2, 3):
        p = pages_dir / f"{n:04d}.md"
        texts.append(p.read_text(encoding="utf-8") if p.exists() else "")
    for text in texts:
        for ln in text.splitlines():
            m = re.match(r"^#{1,3}\s+(.+)$", ln.strip())
            if m and clean_value(m.group(1)):
                return clean_value(m.group(1)), texts[0]
    lines = [ln.strip().lstrip("#").strip() for ln in texts[0].splitlines() if ln.strip()]
    short = [ln for ln in lines if len(ln) < 80]
    if short:
        return clean_value(max(short, key=len)), texts[0]
    return "", texts[0]


def author_after_title(page1: str, title: str) -> str:
    lines = [ln.strip() for ln in page1.splitlines() if ln.strip()]
    for i, ln in enumerate(lines):
        if clean_value(ln.lstrip("#")) != title:
            continue
        # the author is the first short *plain* line after the title; a '#' line is a subtitle
        for nxt in lines[i + 1:]:
            if nxt.startswith("#"):
                continue
            return clean_value(nxt) if len(nxt) < 40 else ""
    return ""


def cmd_finalize(a):
    work, pages_dir, library = Path(a.work), Path(a.pages_dir), Path(a.library)
    partial = read_json(work / "meta.partial.json")
    slug, n = partial["slug"], int(partial["pages"])
    files = sorted(p.name for p in pages_dir.glob("*.md"))
    expect = [f"{i:04d}.md" for i in range(1, n + 1)]
    if files != expect:
        missing = sorted(set(expect) - set(files))
        log(f"finalize FAILED for {slug}: expected {n} pages, found {len(files)}; missing {missing[:10]}")
        return 1

    title, author = partial.get("title"), partial.get("author")
    tfrom, afrom = partial.get("title_from"), partial.get("author_from")
    if not title:
        t, page1 = title_from_ocr(pages_dir)
        if t:
            title, tfrom = t, "ocr"
            if not author:
                au = author_after_title(page1, t)
                if au:
                    author, afrom = au, "ocr"
        else:
            title, tfrom = UNTITLED, "fallback"
    if not author:
        author, afrom = "", "fallback"
    needs_review = tfrom in ("filename", "ocr", "fallback") or afrom in ("filename", "ocr", "fallback")

    dest = library / slug
    if (dest / "pages").exists():
        shutil.rmtree(dest / "pages")
    (dest / "pages").mkdir(parents=True)
    for f in files:
        shutil.copyfile(pages_dir / f, dest / "pages" / f)

    src = dict(partial["source"])
    meta = {
        "slug": slug,
        "title": title,
        "author": author,
        "language": "ar",
        "pages": n,
        "source": src,
        "metadata_from": {"title": tfrom, "author": afrom},
        "needs_review": needs_review,
        "ocr": {"engine": "Nuqta-Arabic-OCR-0.8B", "mode": "markdown", "date": today()},
        "added": today(),
        "plate": None,
    }
    make_plate(work / "source.pdf", dest / "plate.jpg", src["sha1"], Path("site/plates"))
    write_json(dest / "meta.json", meta)
    log(f"finalized {slug}: '{title}' / '{author}' ({n} pages, needs_review={needs_review})")
    print(json.dumps({"slug": slug, "title": title}, ensure_ascii=False))
    return 0


def cmd_inbox_cleanup(a):
    work, library = Path(a.work), Path(a.library)
    uploads = []
    for mp in sorted(work.glob("*/meta.partial.json")):
        p = read_json(mp)
        slug, origin = p["slug"], p.get("origin")
        lib_meta = library / slug / "meta.json"
        if not origin or not lib_meta.exists():
            continue
        f = Path(origin["file"])
        if f.suffix.lower() == ".pdf":
            uploads.append(slug)
            if a.repo:
                m = read_json(lib_meta)
                m["source"]["pdf_url"] = f"https://github.com/{a.repo}/releases/download/sources/{slug}.pdf"
                write_json(lib_meta, m)
            f.unlink(missing_ok=True)
        elif f.suffix.lower() == ".txt" and f.exists():
            line = origin.get("line", "").strip()
            kept = [ln for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() != line]
            if any(ln.strip() and not ln.strip().startswith("#") for ln in kept):
                f.write_text("\n".join(kept) + "\n", encoding="utf-8")
            else:
                f.unlink()
    (work / "upload-list.txt").write_text("\n".join(uploads) + ("\n" if uploads else ""), encoding="utf-8")
    log(f"inbox cleaned; {len(uploads)} PDF(s) to upload to the sources release")
    return 0


# --------------------------------------------------------------------------- site build

AR_DIGITS = str.maketrans("0123456789", "٠١٢٣٤٥٦٧٨٩")
FONTS_URL = ("https://fonts.googleapis.com/css2?family=Noto+Naskh+Arabic:wght@400;500;700"
             "&family=Inter+Tight:wght@300;400;500;600&display=swap")
PLATE_CAPTIONS = {
    "hall.jpg": "قاعة الطعام في قصر العظم بدمشق. صورة أرشيفية من مجموعة ماتسون، مكتبة الكونغرس (ملك عام)، مطبوعة بلون واحد.",
    "colonnade.jpg": "رواق قصر العظم ينعكس في بركة الماء، دمشق. مجموعة ماتسون، مكتبة الكونغرس (ملك عام)، مطبوعة بلون واحد.",
    "fountain.jpg": "نافورة في فناء دار دمشقية. مجموعة ماتسون، مكتبة الكونغرس (ملك عام)، مطبوعة بلون واحد.",
    "manuscript.jpg": "صفحات من مخطوطة عربية. مجموعة ماتسون، مكتبة الكونغرس (ملك عام)، بطباعة سيانوتايب.",
}
PAGE1_CAPTION = "الصفحة الأولى من الكتاب كما ظهرت في المسح الضوئي، مطبوعة بلون واحد."
ICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
        "%3Crect width='32' height='32' fill='%232A3A33'/%3E%3Ctext x='16' y='23' font-size='20' "
        "text-anchor='middle' fill='%23F4F3EE' font-family='serif'%3E%D9%85%3C/text%3E%3C/svg%3E")


def ar(n) -> str:
    return str(n).translate(AR_DIGITS)


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def inline(s: str) -> str:
    return re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", esc(s))


_TAG = re.compile(r"<(/?)([A-Za-z][A-Za-z0-9]*)((?:\s[^<>]*?)?)\s*/?>")
_TABLE_TAGS = {"table", "thead", "tbody", "tr", "th", "td"}


def sanitize_table(raw: str) -> str:
    """Keep only table tags (+ numeric colspan/rowspan); escape everything else."""
    out, pos = [], 0
    for m in _TAG.finditer(raw):
        out.append(esc(raw[pos:m.start()]))
        pos = m.end()
        closing, tag, attrs = m.group(1), m.group(2).lower(), m.group(3) or ""
        if tag in _TABLE_TAGS:
            if closing:
                out.append(f"</{tag}>")
            else:
                keep = "".join(f' {k.lower()}="{v}"' for k, v in
                               re.findall(r"\b(colspan|rowspan)\s*=\s*[\"']?(\d{1,3})[\"']?", attrs, re.I))
                out.append(f"<{tag}{keep}>")
        else:
            out.append(esc(m.group(0)))
    out.append(esc(raw[pos:]))
    return "".join(out)


def parse_md(text: str):
    """The small Markdown subset of brief 6.4 -> [(kind, ...)]."""
    blocks, para, lines, i = [], [], text.replace("\r", "").split("\n"), 0

    def flush():
        if para:
            blocks.append(("p", " ".join(x.strip() for x in para)))
            para.clear()

    while i < len(lines):
        s = lines[i].strip()
        if not s:
            flush()
        elif s.lower().startswith("<table"):
            flush()
            buf = [lines[i]]
            while "</table>" not in buf[-1].lower() and i + 1 < len(lines):
                i += 1
                buf.append(lines[i])
            blocks.append(("table", "\n".join(buf)))
        elif (m := re.match(r"^(#{1,6})\s+(.*)$", s)):
            flush()
            blocks.append(("h", min(len(m.group(1)), 3), m.group(2).strip()))
        elif (m := re.match(r"^[-*•]\s+(.*)$", s)):
            flush()
            if blocks and blocks[-1][0] == "ul":
                blocks[-1][1].append(m.group(1))
            else:
                blocks.append(("ul", [m.group(1)]))
        elif (m := re.match(r"^\d+[.)]\s+(.*)$", s)):
            flush()
            if blocks and blocks[-1][0] == "ol":
                blocks[-1][1].append(m.group(1))
            else:
                blocks.append(("ol", [m.group(1)]))
        else:
            para.append(s)
        i += 1
    flush()
    return blocks


_TERMINAL = set('.؟!:»"…)?')


def ends_terminal(s: str) -> bool:
    s = s.rstrip()
    return (not s) or s[-1] in _TERMINAL


def marker(n: int) -> str:
    return f'<a class="pg" id="p{n}" href="#p{n}">ص {ar(n)}</a>'


def marker_run(ns) -> str:
    """Markers for consecutive pages with no text between them (blank pages) merge into one label,
    'ص ٤–٥'. Every page keeps its own anchor id, so #p4 still works."""
    if len(ns) == 1:
        return marker(ns[0])
    hidden = "".join(f'<a class="pg pg0" id="p{n}" aria-hidden="true" tabindex="-1"></a>' for n in ns[:-1])
    return hidden + f'<a class="pg" id="p{ns[-1]}" href="#p{ns[-1]}">ص {ar(ns[0])}–{ar(ns[-1])}</a>'


def build_items(pages):
    """Pages -> flat items, with unfinished paragraphs joined across page breaks (brief 6.3)."""
    items = []
    for n, text in enumerate(pages, 1):
        items.append(("m", n))
        hn = 0
        for b in parse_md(text):
            if b[0] == "h":
                hn += 1
                items.append(("h", b[1], b[2], n, f"h-{n}-{hn}"))
            elif b[0] == "p":
                items.append(("p", [b[1]], n))
            else:
                items.append((b[0], b[1], n))
    out = []
    for it in items:
        if it[0] == "p":
            k, marks = len(out) - 1, []
            while k >= 0 and out[k][0] == "m":
                marks.append(out[k][1])
                k -= 1
            if k >= 0 and out[k][0] == "p" and not ends_terminal(out[k][1][-1]):
                prev = out[k]
                del out[k + 1:]
                out[k] = ("p", prev[1] + list(reversed(marks)) + it[1], prev[2])
                continue
        out.append(it)
    return out


def render_reader(pages):
    """-> (article inner html, toc [(level, text, page, id)])."""
    out, toc, run = [], [], []
    for it in build_items(pages) + [("end",)]:
        t = it[0]
        if t == "m":
            run.append(it[1])
            continue
        if run:
            out.append(marker_run(run))
            run = []
        if t == "h":
            tag = f"h{it[1] + 1}"
            out.append(f'<{tag} id="{it[4]}">{inline(it[2])}</{tag}>')
            if it[1] <= 2:
                toc.append((it[1], it[2], it[3], it[4]))
        elif t == "p":
            parts, nums = [], []
            for seg in it[1] + [None]:
                if isinstance(seg, int):
                    nums.append(seg)
                    continue
                if nums:
                    parts.append(marker_run(nums))
                    nums = []
                if seg is not None:
                    parts.append(inline(seg))
            out.append("<p>" + " ".join(parts) + "</p>")
        elif t in ("ul", "ol"):
            out.append(f"<{t}>" + "".join(f"<li>{inline(x)}</li>" for x in it[1]) + f"</{t}>")
        elif t == "table":
            out.append('<div class="tbl">' + sanitize_table(it[1]) + "</div>")
    return "\n".join(out), toc


def arabic_ratio(s: str) -> float:
    letters = [c for c in s if c.isalpha()]
    return sum("\u0600" <= c <= "\u06ff" for c in letters) / len(letters) if letters else 0.0


def pick_quote_paragraph(pages_text):
    """First real prose paragraph: long, almost purely Arabic, no markup or long numbers.
    This skips covers, publisher stamps, addresses and tables of contents. -> (paragraph, page) or (None, 0)."""
    for min_len in (150, 60):
        for n, t in enumerate(pages_text, 1):
            for blk in parse_md(t):
                par = blk[1] if blk[0] == "p" else ""
                if len(par) < min_len or arabic_ratio(par) < 0.85 or re.search(r"[<>]", par):
                    continue
                # a table of contents is plain lines full of numbering ("١ - ... ٢ - ..."); prose has almost no digits
                if sum(c.isdigit() for c in par) / len(par) > 0.01:
                    continue
                return par, n
    return None, 0


def make_quote(par: str):
    """A short pull-quote from a paragraph, or None (brief 6.2)."""
    s = " ".join(par.split())
    if len(s) < 60:
        return None
    cut = next((i for i, ch in enumerate(s) if i >= 80 and ch in ".؛،؟!"), None)
    q = s if cut is None else s[:cut]
    end = "."
    if cut is not None and s[cut] in "؟!":
        end = s[cut]
    if len(q) > 140:
        q, end = q[:140].rsplit(" ", 1)[0], "…"
    return q.rstrip(" ،؛,;:.") + end


def quote_html(q: str) -> str:
    """Alternate bold/regular like the reference: by clause if there are enough, else by word groups."""
    body, end = (q[:-1], q[-1]) if q[-1] in ".؟!…" else (q, "")
    clauses = [c.strip() for c in re.split(r"(?<=،)", body) if c.strip()]
    if len(clauses) < 4:
        words, clauses, i, k = body.split(), [], 0, 0
        sizes = [1, 3, 4, 2, 2]
        while i < len(words):
            clauses.append(" ".join(words[i:i + sizes[k % len(sizes)]]))
            i += sizes[k % len(sizes)]
            k += 1
    parts = []
    for i, c in enumerate(clauses):
        text = esc(c + (end if i == len(clauses) - 1 else ""))
        parts.append(f"<b>{text}</b>" if i % 2 == 0 else text)
    return "«" + " ".join(parts) + "»"


def plate_cls(meta) -> str:
    """Page-1 scans are portrait pages: anchor them near the top and move their callouts clear of the text."""
    return "" if meta.get("_big_photo") else " page"


def thumb_cls(meta) -> str:
    return "" if meta.get("_thumb_photo") else " page"


def host_label(meta) -> str:
    src = meta.get("source", {})
    return "رفع مباشر" if src.get("type") == "upload" or not src.get("host") else src["host"]


AUTO_PHOTOS = ["hall.jpg", "colonnade.jpg", "fountain.jpg"]


def plate_info(meta, library: Path, site: Path, covers: str = "page"):
    """-> (big image, caption, thumbnail image, big_is_photo, thumb_is_photo).

    covers = "photo" : a curated Damascus photo everywhere, chosen from the book's id so it never changes (default)
             "page"  : a book's own page 1 everywhere, unless meta["plate"] names a curated photo
             "mixed" : the photo on the home spread and the book page, the page-1 scan as the catalogue thumbnail
    meta["plate"] always wins and is always used everywhere.
    """
    page1 = library / meta["slug"] / "plate.jpg"
    name = meta.get("plate")
    explicit = bool(name)
    if not name and covers in ("photo", "mixed"):
        key = (meta.get("source", {}).get("sha1") or meta["slug"])
        name = AUTO_PHOTOS[int(hashlib.sha1(key.encode()).hexdigest()[:4], 16) % len(AUTO_PHOTOS)]
    if name:
        cand = site / "plates" / name
        if cand.exists():
            thumb_photo = explicit or covers == "photo"
            return cand, PLATE_CAPTIONS.get(name, ""), (cand if thumb_photo else page1), True, thumb_photo
        log(f"  warning: plate '{name}' not found in {site / 'plates'}; using the page-1 plate")
    return page1, PAGE1_CAPTION, page1, False, False


def head(title, desc, base, v_css, v_js, og=None):
    og_tags = f'<meta property="og:image" content="{esc(og)}">' if og else ""
    return f"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
<meta name="description" content="{esc(desc)}">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
<meta property="og:locale" content="ar_AR">
{og_tags}
<link rel="icon" href="{ICON}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS_URL}">
<link rel="stylesheet" href="{base}assets/style.css?v={v_css}">
<script>try{{var p=JSON.parse(localStorage.getItem('maktaba:prefs')||'{{}}');if(p.theme)document.documentElement.dataset.theme=p.theme;if(p.size)document.documentElement.style.setProperty('--read-size',p.size+'rem')}}catch(e){{}}</script>
<script defer src="{base}assets/reader.js?v={v_js}"></script>
</head>"""


def masthead(base) -> str:
    return f"""<header class="mast">
<div class="mast-id"><a class="mast-name" href="{base}">مكتبة</a><span class="mast-sub">فهرس ثقافي للكتب العربية</span></div>
<nav class="mast-nav" aria-label="التنقل الرئيسي"><a href="{base}#index">الفهرس</a><a href="{base}about.html">عن المكتبة</a></nav>
</header>"""


def footer() -> str:
    return """<footer class="foot">
<p>مكتبة — نصوص عربية مُستعادة من المسح الضوئي</p>
<p>صور الألواح: مجموعة ماتسون، مكتبة الكونغرس (ملك عام)</p>
</footer>"""


DOT = '<svg class="co-dot" width="7" height="7" viewBox="0 0 7 7" aria-hidden="true"><circle cx="3.5" cy="3.5" r="3.5" fill="currentColor"/></svg>'


def callouts(meta, only_first=False) -> str:
    """The signature annotation lines: a chip, a 1px line and a 7px dot (brief 6.0 item 4)."""
    c1 = (f'<span class="co co-1"><b class="chip">١ — المصدر: <bdi dir="ltr">{esc(host_label(meta))}</bdi></b>'
          f'<i class="co-line"></i>{DOT}</span>')
    c2 = (f'<span class="co co-2">{DOT}<i class="co-line"></i>'
          '<b class="chip">٢ — التعرّف الضوئي: <bdi dir="ltr">Nuqta OCR</bdi></b></span>')
    return c1 if only_first else c1 + c2


def book_url(base, slug) -> str:
    return f"{base}books/{slug}/"


def home_page(books, base, v_css, v_js, quote_info, plate_caps):
    desc = "فهرس ثقافي للكتب العربية: كتب مطبوعة مُستعادة من المسح الضوئي بنص حيّ قابل للقراءة والبحث."
    h = head("مكتبة — فهرس ثقافي للكتب العربية", desc, base, v_css, v_js,
             og=(f"{base}books/{books[-1]['slug']}/plate.jpg" if books else None))
    if not books:
        return (h + f"""
<body class="home">
<main class="wrap">
{masthead(base)}
<section class="index" id="index"><p class="empty">لا توجد كتب بعد</p></section>
</main>
{footer()}
</body>
</html>
""")
    feat = books[-1]
    num = len(books)
    n3 = ar(f"{num:03d}")
    quote, qpage = quote_info
    tags = "".join(f'<span class="tag">{esc(t)}</span>' for t in feat.get("tags", []))
    if quote:
        qhtml = (f'<span class="rule-v" aria-hidden="true"></span><div class="q-body">'
                 f'<span class="label">المدخل {n3} — أُضيف حديثًا</span>'
                 f'<p class="pull">{quote_html(quote)}</p>'
                 f'<span class="attrib">{esc(feat["author"] + " — " if feat["author"] else "")}{esc(feat["title"])}، ص {ar(qpage)}</span></div>')
    else:
        qhtml = (f'<span class="rule-v" aria-hidden="true"></span><div class="q-body">'
                 f'<span class="label">المدخل {n3} — أُضيف حديثًا</span>'
                 f'<p class="pull">{esc(feat["title"])}</p>'
                 f'<span class="attrib">{esc(feat["author"])}</span></div>')
    entries = []
    for i, b in enumerate(books, 1):
        q = f'{b["title"]} {b["author"]}'.lower()
        entries.append(f"""<a class="entry" href="{book_url(base, b['slug'])}" data-q="{esc(q)}">
<span class="num">{ar(i)}</span><span class="hr"></span>
<span class="thumb"><img class="eplate{thumb_cls(b)}" src="{book_url(base, b['slug'])}thumb.jpg" alt="" loading="lazy">
<span class="tlabel"><span class="etitle">{esc(b['title'])}</span>
<span class="emeta">{esc(b['author'] + ' · ' if b['author'] else '')}{ar(b['pages'])} ص</span></span></span>
</a>""")
    return h + f"""
<body class="home">
<main class="wrap">
<section class="spread" aria-label="الكتاب المختار">
<div class="sp-page sp-text">
{masthead(base)}
<div class="sp-quote">{qhtml}</div>
<div class="sp-act"><a class="btn" href="{book_url(base, feat['slug'])}">اقرأ الكتاب</a>
<span class="small">{ar(feat['pages'])} صفحة · نص كامل · قابل للبحث</span>{tags}</div>
</div>
<div class="sp-page sp-plate">
<div class="pl-head"><span class="label dark">دراسة بصرية</span>
<div class="range"><i class="vr" aria-hidden="true"></i><div class="range-n" dir="ltr">{1:03d}–<br>{feat['pages']:03d}</div></div></div>
<figure class="plate{plate_cls(feat)}"><img src="{book_url(base, feat['slug'])}plate.jpg" alt="لوح أرشيفي لكتاب {esc(feat['title'])}">{callouts(feat)}</figure>
<p class="caption">{esc(plate_caps.get(feat['slug'], ''))}</p>
</div>
</section>
<section class="index" id="index" aria-labelledby="idx-l">
<div class="idx-tools"><label id="idx-l" for="q">ابحث في الفهرس</label><input id="q" type="search" autocomplete="off" placeholder="اكتب عنوانًا أو اسم مؤلف"></div>
<div class="entries">
{chr(10).join(entries)}
</div>
<p class="empty" id="none" hidden>لا نتائج مطابقة</p>
</section>
</main>
{footer()}
</body>
</html>
"""


def book_page(b, pages_text, base, v_css, v_js, num, caption):
    article, toc = render_reader(pages_text)
    slug, n3 = b["slug"], ar(f"{num:03d}")
    src = b.get("source", {})
    links = [f"<span>{ar(b['pages'])} صفحة</span>"]
    if src.get("url"):
        links.append(f'<a href="{esc(src["url"])}" rel="noopener">المصدر</a>')
    if src.get("pdf_url"):
        links.append(f'<a href="{esc(src["pdf_url"])}" rel="noopener">النص الأصلي (PDF)</a>')
    links.append('<a href="book.md" download>تنزيل النص (Markdown)</a>')
    toc_html = ""
    if len(toc) >= 2:
        li = "".join(
            f'<li><a href="#{tid}"><span class="tn">{ar(i)}</span><span class="tt">{inline(text)}</span>'
            f'<span class="tl"></span><span class="tp">ص {ar(pg)}</span></a></li>'
            for i, (lvl, text, pg, tid) in enumerate(toc, 1))
        toc_html = f'<nav class="toc" id="toc" aria-labelledby="toc-h"><h2 id="toc-h" class="label">فهرس المحتويات</h2><ol>{li}</ol></nav>'
    desc = f"{b['title']}" + (f" — {b['author']}" if b["author"] else "") + f". نص كامل قابل للبحث، {ar(b['pages'])} صفحة."
    h = head(f"{b['title']} — مكتبة", desc, base, v_css, v_js, og=f"{base}books/{slug}/plate.jpg")
    author = f'<p class="b-author">{esc(b["author"])}</p>' if b["author"] else ""
    toc_link = '<a class="bar-link" href="#toc">المحتويات</a>' if toc_html else ""
    return h + f"""
<body class="book" data-slug="{esc(slug)}">
<div class="progress" aria-hidden="true"><i></i></div>
<main class="wrap">
{masthead(base)}
<header class="b-head">
<div class="b-text">
<span class="label">المدخل {n3}</span>
<h1>{esc(b['title'])}</h1>
{author}
<p class="b-meta">{' <i aria-hidden="true">·</i> '.join(links)}</p>
</div>
<div class="b-plate"><figure class="plate{plate_cls(b)}"><img src="plate.jpg" alt="لوح أرشيفي لكتاب {esc(b['title'])}">{callouts(b, only_first=True)}</figure><p class="caption">{esc(caption)}</p></div>
</header>
{toc_html}
<div class="reader"><article class="text" id="text" lang="ar">
{article}
</article><aside class="margin" aria-hidden="true"></aside></div>
<div class="bar" role="toolbar" aria-label="أدوات القراءة">
<button type="button" data-act="smaller" aria-label="تصغير الخط">أ−</button>
<button type="button" data-act="larger" aria-label="تكبير الخط">أ+</button>
<span class="sws" role="group" aria-label="المظهر">
<button type="button" class="sw sw-chalk" data-theme="chalk" aria-label="مظهر فاتح"></button>
<button type="button" class="sw sw-sage" data-theme="sage" aria-label="مظهر أخضر"></button>
<button type="button" class="sw sw-night" data-theme="night" aria-label="مظهر داكن"></button>
</span>
{toc_link}
</div>
</main>
{footer()}
</body>
</html>
"""


def about_page(base, v_css, v_js):
    repo = os.environ.get("GITHUB_REPOSITORY")
    gh = (f'<p><a href="https://github.com/{esc(repo)}" rel="noopener">المستودع على GitHub</a></p>' if repo else "")
    return head("عن المكتبة — مكتبة", "كيف تُنتَج نصوص مكتبة، وكيف تُصحَّح.", base, v_css, v_js) + f"""
<body class="about">
<main class="wrap">
{masthead(base)}
<article class="prose">
<span class="label">عن المكتبة</span>
<h1>كتبٌ عربية، بحروفٍ حيّة</h1>
<p>مكتبة فهرسٌ لكتبٍ عربية مطبوعة جرى مسحها ضوئيًا، ثم أُعيدت كتابتها نصًّا يُقرأ على الشاشة بخطٍّ حقيقي بدل صور الصفحات الممسوحة. يمكن تكبير النص وتغيير المظهر والبحث فيه ونسخه وتنزيله.</p>
<p>تُنتَج النصوص آليًا بنموذج التعرّف الضوئي <bdi dir="ltr">Nuqta-Arabic-OCR</bdi> المفتوح المصدر. دقّته عالية على الطباعة الواضحة، لكنه قد يخطئ في كلمة هنا أو هناك، ويزداد الخطأ في المسوح الرديئة.</p>
<p>كل صفحة من كل كتاب ملفّ نصي عادي (<bdi dir="ltr">Markdown</bdi>) في المستودع، يمكن تصحيحه مباشرة من المتصفح، فيُعاد بناء الموقع تلقائيًا. نرحّب بالتصحيحات.</p>
<p>صور الألواح من مجموعة ماتسون في مكتبة الكونغرس، وهي ملك عام.</p>
{gh}
</article>
</main>
{footer()}
</body>
</html>
"""


def load_books(library: Path):
    books = []
    for mp in sorted(library.glob("*/meta.json")):
        m = read_json(mp)
        m.setdefault("author", "")
        m.setdefault("title", UNTITLED)
        m.setdefault("source", {})
        m["_dir"] = mp.parent
        books.append(m)
    books.sort(key=lambda b: (b.get("added", ""), b["slug"]))
    return books


def cmd_build(a):
    library, site, out = Path(a.library), Path(a.site), Path(a.out)
    base = a.base_url if a.base_url.endswith("/") else a.base_url + "/"
    if not base.startswith(("/", "http")):
        base = "/" + base
    books = load_books(library)
    if out.exists():
        shutil.rmtree(out)
    (out / "assets").mkdir(parents=True)
    css, js = (site / "style.css").read_bytes(), (site / "reader.js").read_bytes()
    v_css, v_js = hashlib.sha1(css).hexdigest()[:8], hashlib.sha1(js).hexdigest()[:8]
    (out / "assets" / "style.css").write_bytes(css)
    (out / "assets" / "reader.js").write_bytes(js)
    (out / ".nojekyll").write_text("", encoding="utf-8")
    try:
        from PIL import Image
    except ImportError:
        Image = None

    catalog, plate_caps, quote_info = [], {}, (None, 0)
    for i, b in enumerate(books, 1):
        slug, d = b["slug"], b["_dir"]
        pages_text = []
        files = sorted((d / "pages").glob("*.md"))
        if len(files) != b.get("pages", len(files)):
            log(f"  warning: {slug} has {len(files)} page files but meta says {b.get('pages')}")
        for f in files:
            pages_text.append(strip_artifacts(f.read_text(encoding="utf-8")))
        b["pages"] = len(pages_text)
        bo = out / "books" / slug
        bo.mkdir(parents=True)
        plate_src, caption, thumb_src, b["_big_photo"], b["_thumb_photo"] = plate_info(b, library, site, a.covers)
        plate_caps[slug] = caption
        if Image:
            full = Image.open(plate_src).convert("RGB")
            full.thumbnail((900, 1400))
            full.save(bo / "plate.jpg", "JPEG", quality=80, optimize=True, progressive=True)
            th = Image.open(thumb_src).convert("RGB")
            th.thumbnail((480, 480))
            th.save(bo / "thumb.jpg", "JPEG", quality=78, optimize=True, progressive=True)
        else:
            shutil.copyfile(plate_src, bo / "plate.jpg")
            shutil.copyfile(thumb_src, bo / "thumb.jpg")
        (bo / "book.md").write_text(
            "".join(f"<!-- page {n} -->\n\n{t.rstrip()}\n\n" for n, t in enumerate(pages_text, 1)), encoding="utf-8")
        (bo / "index.html").write_text(book_page(b, pages_text, base, v_css, v_js, i, caption), encoding="utf-8")
        pub = {k: v for k, v in b.items() if not k.startswith("_")}
        pub["url"] = book_url(base, slug)
        catalog.append(pub)
        if i == len(books):  # the featured (latest) book supplies the pull-quote
            par, qpage = pick_quote_paragraph(pages_text)
            q = make_quote(par) if par else None
            if q:
                quote_info = (q, qpage)
    (out / "index.html").write_text(home_page(books, base, v_css, v_js, quote_info, plate_caps), encoding="utf-8")
    (out / "about.html").write_text(about_page(base, v_css, v_js), encoding="utf-8")
    (out / "library.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    log(f"built {len(books)} book(s) into {out} (base {base})")
    return 0


# --------------------------------------------------------------------------- CLI

def main(argv=None):
    ap = argparse.ArgumentParser(prog="maktaba", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("fetch", help="download/copy PDFs and resolve metadata")
    p.add_argument("--source", action="append", help="URL or local path (repeatable)")
    p.add_argument("--inbox", help="also process every PDF and .txt link file in this folder")
    p.add_argument("--title")
    p.add_argument("--author")
    p.add_argument("--work", default="work")
    p.add_argument("--library", default="library")
    p.set_defaults(fn=cmd_fetch)

    p = sub.add_parser("plan", help="print the OCR matrix as JSON")
    p.add_argument("--work", default="work")
    p.add_argument("--max-shards", type=int, default=20)
    p.add_argument("--pages-per-shard", type=int, default=8)
    p.set_defaults(fn=cmd_plan)

    p = sub.add_parser("ocr", help="OCR a page range")
    p.add_argument("--pdf", required=True)
    p.add_argument("--out", required=True)
    p.add_argument("--first", type=int, required=True)
    p.add_argument("--last", type=int, required=True)
    p.set_defaults(fn=cmd_ocr)

    p = sub.add_parser("finalize", help="write library/<slug>/ from OCR pages")
    p.add_argument("--work", required=True, help="work/<slug>")
    p.add_argument("--pages-dir", required=True)
    p.add_argument("--library", default="library")
    p.set_defaults(fn=cmd_finalize)

    p = sub.add_parser("inbox-cleanup", help="tidy inbox/ after a successful run")
    p.add_argument("--work", default="work")
    p.add_argument("--library", default="library")
    p.add_argument("--repo", help="owner/name, used for sources-release asset URLs")
    p.set_defaults(fn=cmd_inbox_cleanup)

    p = sub.add_parser("build", help="build the static site")
    p.add_argument("--library", default="library")
    p.add_argument("--site", default="site")
    p.add_argument("--out", default="_site")
    p.add_argument("--base-url", default="/")
    p.add_argument("--covers", choices=["page", "photo", "mixed"], default="photo",
                   help="book images: curated photos (default), the book's own page 1, or photos on the spread + page-1 thumbnails")
    p.set_defaults(fn=cmd_build)

    a = ap.parse_args(argv)
    sys.exit(a.fn(a) or 0)


if __name__ == "__main__":
    main()
