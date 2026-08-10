"""
Scrape manpower.php - extract all "By-the-Numbers" metrics
including percentages, population figures, and branch-specific headcount
"""
import csv, re, time
from pathlib import Path
from playwright.sync_api import sync_playwright, TimeoutError as PWTimeout
from bs4 import BeautifulSoup

BASE = "https://www.warpowerindia.com"
UA   = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0 Safari/537.36"

def clean(t):
    if not t: return ""
    return re.sub(r"\s+", " ", t).strip()

def fetch_html(url):
    pw = sync_playwright().start()
    br = pw.chromium.launch(headless=True)
    ctx = br.new_context(user_agent=UA, viewport={"width":1440,"height":900})
    page = ctx.new_page()
    try:
        page.goto(url, wait_until="networkidle", timeout=30000)
        for i in range(1,8):
            page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {i/7})")
            page.wait_for_timeout(500)
        html = page.content()
    except PWTimeout:
        html = ""
    finally:
        page.close(); ctx.close(); br.close(); pw.stop()
    return html

def parse_manpower(html):
    soup = BeautifulSoup(html, "html.parser")
    for t in soup.find_all(["script","style","noscript"]): t.decompose()

    records = []

    # --- 1. Dump ALL text from page for inspection ---
    body_text = soup.get_text(separator="\n")
    Path("data/_manpower_raw_text.txt").write_text(body_text, encoding="utf-8")
    print("Raw text saved -> data/_manpower_raw_text.txt")

    # --- 2. Find all unique class combos with numbers ---
    import re as _re
    print("\n=== Elements containing large numbers ===")
    seen = set()
    for el in soup.find_all(True):
        txt = clean(el.get_text())
        # Match things like 1,389,637,446 or 47.0% or 2,527,000
        if _re.search(r"\d[\d,\.]+", txt) and len(txt) < 80:
            key = el.name + "." + ".".join(sorted(el.get("class",[])))
            if key not in seen:
                seen.add(key)
                print(f"  {key:60s} | {txt[:70]}")

    # --- 3. Try to pull structured stat cards ---
    print("\n=== Trying plateItems / lineWrapper / typeBalanceWrapper ===")
    for sel in [".plateItems", ".lineWrapper", ".typeBalanceWrapper",
                ".pulseContainers", ".breakdownFlex", "[class*='stat']",
                "[class*='manpower']", "[class*='personnel']", "[class*='number']"]:
        els = soup.select(sel)
        if els:
            print(f"\n[{sel}] -> {len(els)} found")
            for e in els[:5]:
                print(f"  TEXT: {clean(e.get_text())[:100]}")

    # --- 4. All divs that have % or large comma numbers ---
    print("\n=== Divs/spans with percentage or big numbers ===")
    for el in soup.find_all(["div","span","td","p","h2","h3","h4"]):
        txt = clean(el.get_text())
        if _re.match(r"^[\d,\.]+%?$", txt) and len(txt) > 2:
            cls = " ".join(el.get("class",[]))
            print(f"  <{el.name} class='{cls}'> {txt}")

    return records

if __name__ == "__main__":
    Path("data").mkdir(exist_ok=True)
    print("Fetching manpower.php ...")
    html = fetch_html(f"{BASE}/manpower.php")
    if html:
        print(f"Got {len(html)} bytes")
        parse_manpower(html)
    else:
        print("Failed to fetch!")
