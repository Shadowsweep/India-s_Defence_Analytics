"""
=============================================================================
WarPowerIndia Web Scraping Pipeline
=============================================================================
Target   : https://www.warpowerindia.com/
Purpose  : Extract defence metrics, data tables, articles & image assets
           for ingestion into a PowerBI dashboard.
Output   : data/metrics.csv, data/articles.csv, data/images.csv,
           data/raw_tables.csv, assets/ (downloaded images)
Requires : Python 3.10+  |  See requirements.txt
=============================================================================

USAGE
-----
    # One-time browser setup (run once):
    playwright install chromium

    # Run the full pipeline:
    python scraper.py

    # Optional flags:
    python scraper.py --headless false   # show the browser window
    python scraper.py --pages 10         # crawl at most 10 pages
    python scraper.py --delay 2.5        # seconds between requests

POWERBI MAPPING
---------------
    metrics.csv     -> KPI cards / gauge visuals
                       Columns: name, value, unit, category, source_url

    articles.csv    -> News timeline / slicer visuals
                       Columns: title, date, summary, url, image_url, source_url

    raw_tables.csv  -> Matrix / table visuals
                       Columns: table_id, row_index, source_url, col_N_<header>...

    images.csv      -> Image grid / report embed
                       Columns: alt_text, src_url, local_path, source_url

    combined.json   -> Optional: direct REST API source in PowerBI
=============================================================================
"""

import argparse
import csv
import hashlib
import json
import logging
import os
import re
import time
import urllib.parse
import urllib.robotparser
from dataclasses import dataclass, field, fields, asdict
from pathlib import Path
from typing import Optional

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout

# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

BASE_URL = "https://www.warpowerindia.com/"

USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 13_4) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
]

DATA_DIR       = Path("data")
ASSETS_DIR     = Path("assets")
DEFAULT_DELAY  = 2.0          # polite crawl delay in seconds
PAGE_TIMEOUT   = 30_000       # ms to wait for page load

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler("scraper.log", encoding="utf-8"),
    ],
)
log = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class Metric:
    name: str
    value: str
    unit: str
    category: str
    source_url: str


@dataclass
class Article:
    title: str
    date: str
    summary: str
    url: str
    image_url: str
    source_url: str


@dataclass
class ImageAsset:
    alt_text: str
    src_url: str
    local_path: str
    source_url: str


@dataclass
class RawTableRow:
    table_id: str
    row_index: int
    source_url: str
    columns: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Utilities
# ---------------------------------------------------------------------------

def rotate_ua(index: int) -> str:
    return USER_AGENTS[index % len(USER_AGENTS)]


def slugify(text: str) -> str:
    text = re.sub(r"[^\w\s-]", "", text.lower())
    return re.sub(r"[\s_-]+", "_", text).strip("_")[:60]


def normalise_url(href: str, base: str) -> Optional[str]:
    if not href or href.startswith(("mailto:", "tel:", "javascript:")):
        return None
    return urllib.parse.urljoin(base, href)


def is_same_domain(url: str, base: str) -> bool:
    return urllib.parse.urlparse(url).netloc == urllib.parse.urlparse(base).netloc


def clean_text(text: Optional[str]) -> str:
    if not text:
        return ""
    return re.sub(r"\s+", " ", text).strip()


# ---------------------------------------------------------------------------
# robots.txt compliance
# ---------------------------------------------------------------------------

class RobotsChecker:
    """
    Fetches robots.txt raw and only applies rules when genuine
    User-agent / Disallow directives are present (avoids misreading
    comment-only or content-signal files as Disallow-all).
    """
    def __init__(self, base_url: str, ua: str = "*"):
        import re as _re
        self.ua     = ua
        self._rp    = None
        self._delay = DEFAULT_DELAY
        robots_url  = urllib.parse.urljoin(base_url, "/robots.txt")
        try:
            resp = requests.get(robots_url, timeout=10,
                                headers={"User-Agent": rotate_ua(0)})
            raw = resp.text
            # Only engage stdlib parser when file has real User-agent blocks
            if _re.search(r"^User-agent", raw, _re.MULTILINE | _re.IGNORECASE):
                rp = urllib.robotparser.RobotFileParser()
                rp.set_url(robots_url)
                rp.parse(raw.splitlines())
                self._rp = rp
                d = rp.crawl_delay(ua)
                self._delay = float(d) if d else DEFAULT_DELAY
                log.info("robots.txt parsed (has User-agent rules).")
            else:
                log.info("robots.txt has no Disallow rules — crawling allowed.")
        except Exception as exc:
            log.warning("Could not read robots.txt (%s) — allowing all.", exc)

    def can_fetch(self, url: str) -> bool:
        if self._rp is None:
            return True
        ok = self._rp.can_fetch(self.ua, url)
        if not ok:
            log.warning("robots.txt DISALLOWS: %s", url)
        return ok

    @property
    def crawl_delay(self) -> float:
        return self._delay


# ---------------------------------------------------------------------------
# Playwright browser fetcher
# ---------------------------------------------------------------------------

class PlaywrightFetcher:
    def __init__(self, headless: bool = True, ua_index: int = 0):
        self._headless = headless
        self._ua = rotate_ua(ua_index)
        self._pw = self._browser = self._ctx = None

    def start(self):
        self._pw      = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self._headless)
        self._ctx     = self._new_context(self._ua)
        log.info("Browser started (headless=%s).", self._headless)

    def stop(self):
        for obj in (self._ctx, self._browser, self._pw):
            try:
                if obj:
                    obj.close() if hasattr(obj, "close") else obj.stop()
            except Exception:
                pass
        log.info("Browser stopped.")

    def _new_context(self, ua: str):
        return self._browser.new_context(
            user_agent=ua,
            viewport={"width": 1440, "height": 900},
            locale="en-IN",
        )

    def rotate_context(self, ua_index: int):
        try:
            self._ctx.close()
        except Exception:
            pass
        self._ua  = rotate_ua(ua_index)
        self._ctx = self._new_context(self._ua)
        log.debug("Rotated UA -> %s...", self._ua[:50])

    def fetch(self, url: str, scroll: bool = True) -> str:
        page = self._ctx.new_page()
        try:
            page.goto(url, timeout=PAGE_TIMEOUT, wait_until="networkidle")
            if scroll:
                for i in range(1, 6):
                    page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {i/5})")
                    page.wait_for_timeout(700)
            return page.content()
        except PWTimeout:
            log.error("Timeout: %s", url)
        except Exception as exc:
            log.error("Fetch error %s: %s", url, exc)
        finally:
            page.close()
        return ""


# ---------------------------------------------------------------------------
# HTML parser / extractor
# ---------------------------------------------------------------------------

class WarpowerParser:
    # CSS selectors — specific to generic, first match wins per element
    # Site-specific selectors discovered from live warpowerindia.com HTML
    METRIC_SELECTORS = [
        # Category breakdown rows: Combat/666, Helos/976, etc.
        {"container": ".lineWrapper",        "name": ".lineTextWrapper",            "value": ".textJumbo"},
        # Individual asset cards: Su-30MKI / 260 units
        {"container": ".rightCol",           "name": ".textBold.textLarge.textWhite", "value": ".textJumbo"},
        # Homepage ataGlance plates
        {"container": ".plateItems",         "name": ".textNormal",                  "value": ".textBold.textJumbo"},
        # typeBalance blocks: Air Force/41
        {"container": ".typeBalanceWrapper", "name": ".textNormal",                  "value": ".textBold.textJumbo"},
    ]

    ARTICLE_SELECTORS = [
        # warpowerindia.com uses <a class="picTrans"> wrapping title + summary spans
        {"container": "a.picTrans",         "title": ".textBold.textLargest.textWhite",
         "date": None,   "summary": ".textLarge.textWhite",  "link": None,  "img": "img"},
        {"container": ".wrapperEntries",    "title": ".textBold.textLargest.textWhite",
         "date": None,   "summary": ".textLarge.textWhite",  "link": "a",   "img": "img"},
    ]

    def __init__(self, base_url: str):
        self.base = base_url

    def parse(self, html: str, page_url: str) -> dict:
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup.find_all(["script","style","noscript","nav","footer","iframe","aside"]):
            tag.decompose()
        return {
            "metrics":  self._metrics(soup, page_url),
            "articles": self._articles(soup, page_url),
            "images":   self._images(soup, page_url),
            "tables":   self._tables(soup, page_url),
        }

    # -- metrics ------------------------------------------------------------
    def _metrics(self, soup, page_url):
        results, seen = [], set()
        for sel in self.METRIC_SELECTORS:
            for box in soup.select(sel["container"]):
                n_el = box.select_one(sel["name"])
                v_el = box.select_one(sel["value"])
                if not n_el and not v_el:
                    continue
                name  = clean_text(n_el.get_text()) if n_el else "Unknown"
                raw   = clean_text(v_el.get_text()) if v_el else ""
                value, unit = self._split_value_unit(raw)
                cat   = self._infer_category(box)
                key   = (name.lower(), value)
                if key in seen or not value:
                    continue
                seen.add(key)
                results.append(Metric(name=name, value=value, unit=unit, category=cat, source_url=page_url))
        # Also parse fleet-total headings: "Fleet Strength (Total Units): 2,430 Aircraft"
        import re as _re
        for h in soup.find_all(["h2","h3","h4"]):
            txt = clean_text(h.get_text())
            m = _re.search(r": ([\d,]+) ([A-Za-z][A-Za-z /\-]{1,30})$", txt)
            if m:
                value = m.group(1).replace(",","")
                unit  = m.group(2).strip()
                name  = txt[:txt.rfind(":")].strip()
                cat   = self._infer_category(h)
                key   = (name.lower(), value)
                if key not in seen:
                    seen.add(key)
                    results.append(Metric(name=name, value=value, unit=unit, category=cat, source_url=page_url))

        log.info("  metrics: %d", len(results))
        return results

    @staticmethod
    def _split_value_unit(raw):
        raw = raw.replace(",", "").replace("₹", "").replace("$", "").strip()
        m = re.match(r"^([\d.]+)\s*(.*)", raw)
        if m:
            return m.group(1), clean_text(m.group(2))
        m2 = re.search(r"([\d,]+\.?\d*)", raw)
        if m2:
            return m2.group(1).replace(",", ""), raw.replace(m2.group(1), "").strip(" :%")
        return raw, ""

    @staticmethod
    def _infer_category(el):
        for parent in el.parents:
            h = parent.find(["h1","h2","h3"])
            if h:
                return clean_text(h.get_text())
            sid = parent.get("id","")
            if sid:
                return sid.replace("-"," ").replace("_"," ").title()
        return "General"

    # -- articles -----------------------------------------------------------
    def _articles(self, soup, page_url):
        results, seen_urls = [], set()
        for sel in self.ARTICLE_SELECTORS:
            for card in soup.select(sel["container"]):
                t_sel = sel.get("title");   t = card.select_one(t_sel) if t_sel else None
                d_sel = sel.get("date");    d = card.select_one(d_sel) if d_sel else None
                s_sel = sel.get("summary"); s = card.select_one(s_sel) if s_sel else None
                i_sel = sel.get("img");     im = card.select_one(i_sel) if i_sel else None
                # picTrans: the card IS the <a>; else look for child link
                if card.name == "a":
                    href = card.get("href","")
                elif sel.get("link"):
                    l = card.select_one(sel["link"]); href = l.get("href","") if l else ""
                else:
                    href = ""
                title   = clean_text(t.get_text()) if t else ""
                date    = clean_text(d.get_text()) if d else ""
                summary = clean_text(s.get_text()) if s else ""
                url     = normalise_url(href, page_url) or page_url
                img_url = self._resolve_img(im, page_url) if im else ""
                if not title or url in seen_urls:
                    continue
                seen_urls.add(url)
                results.append(Article(title=title, date=date, summary=summary,
                                       url=url, image_url=img_url, source_url=page_url))
        log.info("  articles: %d", len(results))
        return results

    # -- images -------------------------------------------------------------
    def _images(self, soup, page_url):
        results, seen = [], set()
        for img in soup.find_all("img"):
            src = self._resolve_img(img, page_url)
            if not src or src in seen:
                continue
            if any(x in src for x in ["pixel","tracking","1x1","spacer","icon"]):
                continue
            seen.add(src)
            results.append(ImageAsset(alt_text=clean_text(img.get("alt","")),
                                       src_url=src, local_path="", source_url=page_url))
        log.info("  images: %d", len(results))
        return results

    def _resolve_img(self, img_el, base_url):
        for attr in ("src","data-src","data-lazy-src","data-original"):
            val = img_el.get(attr,"").strip()
            if val and not val.startswith("data:"):
                return normalise_url(val, base_url) or ""
        srcset = img_el.get("srcset","")
        if srcset:
            parts = [p.strip().split() for p in srcset.split(",") if p.strip()]
            if parts:
                return normalise_url(parts[-1][0], base_url) or ""
        return ""

    # -- tables -------------------------------------------------------------
    def _tables(self, soup, page_url):
        rows = []
        tables = soup.find_all("table")
        for t_idx, table in enumerate(tables):
            headers = [clean_text(th.get_text()) for th in table.find_all("th")]
            row_idx = 0
            for tr in table.find_all("tr"):
                cells = [clean_text(td.get_text()) for td in tr.find_all(["td","th"])]
                if not any(cells):
                    continue
                col_map = {}
                for c_idx, cell in enumerate(cells):
                    hdr = headers[c_idx] if c_idx < len(headers) else f"col_{c_idx}"
                    col_map[f"col_{c_idx}_{slugify(hdr)}"] = cell
                rows.append(RawTableRow(
                    table_id=f"table_{t_idx+1}_of_{len(tables)}",
                    row_index=row_idx, source_url=page_url, columns=col_map))
                row_idx += 1
        log.info("  table rows: %d", len(rows))
        return rows


# ---------------------------------------------------------------------------
# Image downloader
# ---------------------------------------------------------------------------

class ImageDownloader:
    def __init__(self, dest: Path, session: requests.Session):
        self.dest = dest
        self.dest.mkdir(parents=True, exist_ok=True)
        self.session = session

    def download(self, asset: ImageAsset) -> str:
        try:
            ext   = Path(urllib.parse.urlparse(asset.src_url).path).suffix or ".jpg"
            name  = hashlib.md5(asset.src_url.encode()).hexdigest()[:12] + ext
            local = self.dest / name
            if local.exists():
                return str(local)
            resp = self.session.get(asset.src_url, timeout=15, stream=True)
            resp.raise_for_status()
            with open(local, "wb") as f:
                for chunk in resp.iter_content(8192):
                    f.write(chunk)
            return str(local)
        except Exception as exc:
            log.warning("Image download failed (%s): %s", asset.src_url, exc)
            return ""


# ---------------------------------------------------------------------------
# CSV / JSON export
# ---------------------------------------------------------------------------

def write_csv(path: Path, rows: list):
    if not rows:
        log.info("No data to write -> %s", path)
        return
    path.parent.mkdir(parents=True, exist_ok=True)

    if isinstance(rows[0], RawTableRow):
        all_cols = []
        for r in rows:
            for k in r.columns:
                if k not in all_cols:
                    all_cols.append(k)
        headers = ["table_id","row_index","source_url"] + all_cols
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                row_dict = {"table_id": r.table_id, "row_index": r.row_index, "source_url": r.source_url}
                row_dict.update(r.columns)
                w.writerow(row_dict)
    else:
        headers = [f.name for f in fields(rows[0])]
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=headers, extrasaction="ignore")
            w.writeheader()
            for r in rows:
                w.writerow(asdict(r))

    log.info("Saved -> %s  (%d rows)", path, len(rows))


# ---------------------------------------------------------------------------
# BFS link crawler
# ---------------------------------------------------------------------------

def extract_links(html: str, base_url: str) -> list[str]:
    soup = BeautifulSoup(html, "html.parser")
    links = set()
    for a in soup.find_all("a", href=True):
        url = normalise_url(a["href"], base_url)
        if url and is_same_domain(url, base_url):
            links.add(url.split("#")[0])
    return list(links)


class BFSCrawler:
    def __init__(self, base_url, robots, delay, max_pages=None):
        self.base      = base_url
        self.robots    = robots
        self.delay     = delay
        self.max_pages = max_pages
        self._visited  = set()
        self._queue    = [base_url]

    def __iter__(self):
        count = 0
        while self._queue:
            if self.max_pages and count >= self.max_pages:
                break
            url = self._queue.pop(0)
            if url in self._visited or not self.robots.can_fetch(url):
                continue
            self._visited.add(url)
            yield url
            count += 1
            time.sleep(self.delay)

    def add_links(self, links):
        for lnk in links:
            if lnk and lnk not in self._visited and lnk not in self._queue:
                self._queue.append(lnk)


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------

class Pipeline:
    def __init__(self, headless, delay, max_pages):
        self.robots      = RobotsChecker(BASE_URL)
        self.fetcher     = PlaywrightFetcher(headless=headless)
        self.parser      = WarpowerParser(BASE_URL)
        self.session     = requests.Session()
        self.session.headers["User-Agent"] = rotate_ua(0)
        self.downloader  = ImageDownloader(ASSETS_DIR, self.session)
        self.delay       = max(delay, self.robots.crawl_delay)
        self.max_pages   = max_pages

        self.metrics:  list[Metric]      = []
        self.articles: list[Article]     = []
        self.images:   list[ImageAsset]  = []
        self.tables:   list[RawTableRow] = []

    def run(self):
        log.info("=" * 60)
        log.info("WarPowerIndia Pipeline - START")
        log.info("=" * 60)

        crawler = BFSCrawler(BASE_URL, self.robots, self.delay, self.max_pages)
        self.fetcher.start()
        try:
            for i, url in enumerate(crawler):
                log.info("[%d] Scraping -> %s", i+1, url)
                html = self.fetcher.fetch(url)
                if not html:
                    continue

                result = self.parser.parse(html, url)
                self.metrics.extend(result["metrics"])
                self.articles.extend(result["articles"])
                self.images.extend(result["images"])
                self.tables.extend(result["tables"])

                crawler.add_links(extract_links(html, BASE_URL))

                if (i + 1) % 3 == 0:
                    self.fetcher.rotate_context(i + 1)
        finally:
            self.fetcher.stop()

        log.info("Downloading %d images...", len(self.images))
        for asset in self.images:
            asset.local_path = self.downloader.download(asset)

        write_csv(DATA_DIR / "metrics.csv",    self.metrics)
        write_csv(DATA_DIR / "articles.csv",   self.articles)
        write_csv(DATA_DIR / "images.csv",     self.images)
        write_csv(DATA_DIR / "raw_tables.csv", self.tables)

        combined = {
            "metrics":  [asdict(m) for m in self.metrics],
            "articles": [asdict(a) for a in self.articles],
            "images":   [asdict(i) for i in self.images],
        }
        out = DATA_DIR / "combined.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(combined, indent=2, ensure_ascii=False), encoding="utf-8")
        log.info("Saved -> %s", out)

        log.info("=" * 60)
        log.info("DONE  metrics=%d  articles=%d  images=%d  table_rows=%d",
                 len(self.metrics), len(self.articles), len(self.images), len(self.tables))
        log.info("=" * 60)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main():
    ap = argparse.ArgumentParser(description="WarPowerIndia scraper -> PowerBI CSVs")
    ap.add_argument("--headless", type=lambda x: x.lower() != "false", default=True)
    ap.add_argument("--pages",    type=int,   default=None)
    ap.add_argument("--delay",    type=float, default=DEFAULT_DELAY)
    args = ap.parse_args()

    Pipeline(headless=args.headless, delay=args.delay, max_pages=args.pages).run()


if __name__ == "__main__":
    main()


