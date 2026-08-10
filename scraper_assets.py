"""
============================================================
WarPowerIndia - Detailed Asset Card Scraper
============================================================
Extracts every field visible on each equipment card:
  service_branch, assessment, assessment_status,
  units, model_name_short, model_name_full,
  role, description, origin_country, origin_flag_url,
  asset_image_url, page, page_url

Output: data/assets_detailed.csv  (PowerBI-ready)
============================================================
"""

import csv, re, time, urllib.parse, logging
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
from bs4 import BeautifulSoup

logging.basicConfig(level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(),
              logging.FileHandler("scraper_assets.log", encoding="utf-8")])
log = logging.getLogger(__name__)

BASE = "https://www.warpowerindia.com"
UA   = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0 Safari/537.36"

# All pages that contain asset cards
ASSET_PAGES = {
    "Air Power"   : f"{BASE}/airpower.php",
    "Land Power"  : f"{BASE}/landpower.php",
    "Naval Power" : f"{BASE}/navalpower.php",
    "Drone Force" : f"{BASE}/droneforce.php",
    "Manpower"    : f"{BASE}/manpower.php",
}

# Map assessment border-color -> human readable status
ASSESSMENT_COLOR_MAP = {
    "#00f"  : "Modern Solution",
    "#0000ff": "Modern Solution",
    "#ff0"  : "Aging / Requires Attention",
    "#ffff00": "Aging / Requires Attention",
    "#f00"  : "Critical / Outdated",
    "#ff0000": "Critical / Outdated",
    "#0f0"  : "Indigenous / Homegrown",
    "#00ff00": "Indigenous / Homegrown",
    "#fff"  : "Standard",
}

def clean(text):
    if not text: return ""
    return re.sub(r"\s+", " ", text).strip()

def country_from_flag(src):
    """Extract country name from flag image path e.g. /imgs/flags/israel.jpg -> Israel"""
    if not src: return ""
    name = Path(urllib.parse.urlparse(src).path).stem
    return name.replace("-", " ").replace("_", " ").title()

def resolve_url(src, base=BASE):
    if not src: return ""
    return urllib.parse.urljoin(base, src)

def parse_assessment_color(style_str):
    """Extract border-bottom color from inline style."""
    if not style_str: return ""
    m = re.search(r"border-bottom:[^;]*?(#[0-9a-fA-F]{3,6}|rgba?\([^)]+\))", style_str)
    if m:
        raw = m.group(1).lower()
        return ASSESSMENT_COLOR_MAP.get(raw, raw)
    return ""

def extract_cards(html, page_label, page_url):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup.find_all(["script","style","noscript"]): t.decompose()

    records = []
    cards = soup.find_all("div", class_="mainCol")
    log.info("  [%s] %d cards found", page_label, len(cards))

    for card in cards:
        rec = {
            "page":             page_label,
            "page_url":         page_url,
            "service_branch":   "",
            "assessment":       "",
            "assessment_status":"",
            "units":            "",
            "model_name_short": "",
            "model_name_full":  "",
            "role":             "",
            "description":      "",
            "origin_country":   "",
            "origin_flag_url":  "",
            "asset_image_url":  "",
        }

        # --- Service branch (top-left label) --------------------------------
        branch_el = card.select_one("span.textWhite.textNormal.textBold, span.textBold.textNormal.textWhite")
        if branch_el:
            rec["service_branch"] = clean(branch_el.get_text())

        # --- Assessment box -------------------------------------------------
        abox = card.select_one(".assessmentBox")
        if abox:
            rec["assessment"] = clean(abox.get_text())
            style = abox.get("style","")
            rec["assessment_status"] = parse_assessment_color(style)

        # --- Asset image (leftCol) ------------------------------------------
        img_el = card.select_one(".leftCol img.entryImg, .leftCol img")
        if img_el:
            for attr in ("src","data-src","data-lazy-src"):
                v = img_el.get(attr,"").strip()
                if v and not v.startswith("data:"):
                    rec["asset_image_url"] = resolve_url(v)
                    break

        # --- Country of origin flag -----------------------------------------
        flag_el = card.select_one("img.flagMinStyling")
        if flag_el:
            flag_src = flag_el.get("src","")
            rec["origin_flag_url"]  = resolve_url(flag_src)
            rec["origin_country"]   = country_from_flag(flag_src)

        # --- Units ----------------------------------------------------------
        units_el = card.select_one(".textJumbo")
        if units_el:
            rec["units"] = clean(units_el.get_text()).replace(",","")

        # --- Model name (short yellow + full in parens) ----------------------
        model_el = card.select_one(".textYellowOrange")
        if model_el:
            rec["model_name_short"] = clean(model_el.get_text())

        # Full name span: "Su-30MKI (Sukhoi Su-30 (Flanker-H))"
        full_name_el = card.select_one(
            "span.textWhite.textLarge.textBold, span.textLarge.textBold.textWhite"
        )
        if full_name_el:
            full = clean(full_name_el.get_text())
            # Extract the part in parentheses as full_model_name
            m = re.search(r"\((.+)\)$", full)
            rec["model_name_full"] = m.group(1).strip() if m else full

        # --- Role -----------------------------------------------------------
        role_el = card.select_one("span.textNormal.textLtstGray, span.textLtstGray.textNormal")
        if role_el:
            rec["role"] = clean(role_el.get_text()).lstrip("Role:").strip()

        # --- Description ----------------------------------------------------
        desc_el = card.select_one("span.textSmall1.textWhite, span.textWhite.textSmall1")
        if desc_el:
            rec["description"] = clean(desc_el.get_text())

        # Only add if we have at least model or units
        if rec["model_name_short"] or rec["units"]:
            records.append(rec)

    return records


def main():
    log.info("="*60)
    log.info("Asset Card Detailed Scraper - START")
    log.info("="*60)

    all_records = []

    pw = sync_playwright().start()
    br = pw.chromium.launch(headless=True)
    ctx = br.new_context(user_agent=UA, viewport={"width":1440,"height":900}, locale="en-IN")

    for label, url in ASSET_PAGES.items():
        log.info("Fetching: %s -> %s", label, url)
        page = ctx.new_page()
        try:
            page.goto(url, wait_until="networkidle", timeout=30000)
            # Scroll fully to trigger lazy-load images
            for i in range(1, 8):
                page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {i/7})")
                page.wait_for_timeout(600)
            html = page.content()
        except PWTimeout:
            log.error("Timeout on %s", url)
            html = ""
        finally:
            page.close()

        if html:
            records = extract_cards(html, label, url)
            all_records.extend(records)
            log.info("  -> %d assets extracted from %s", len(records), label)

        time.sleep(2)   # polite delay

    ctx.close(); br.close(); pw.stop()

    # Write CSV
    if not all_records:
        log.warning("No records found!")
        return

    out_path = Path("data") / "assets_detailed.csv"
    out_path.parent.mkdir(exist_ok=True)
    headers = [
        "page", "page_url", "service_branch", "assessment", "assessment_status",
        "units", "model_name_short", "model_name_full", "role",
        "description", "origin_country", "origin_flag_url", "asset_image_url"
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=headers)
        w.writeheader()
        w.writerows(all_records)

    log.info("="*60)
    log.info("DONE  ->  %d total asset records", len(all_records))
    log.info("Saved ->  %s", out_path)
    log.info("="*60)

    # Quick summary by page
    from collections import Counter
    by_page = Counter(r["page"] for r in all_records)
    for pg, cnt in sorted(by_page.items()):
        log.info("  %-15s : %d assets", pg, cnt)

    # Country distribution
    by_country = Counter(r["origin_country"] for r in all_records if r["origin_country"])
    log.info("\nOrigin country breakdown:")
    for country, cnt in by_country.most_common():
        log.info("  %-20s : %d", country, cnt)

if __name__ == "__main__":
    main()
