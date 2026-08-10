"""Extract manpower.php data into manpower.csv"""
import csv, re
from pathlib import Path
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

BASE = "https://www.warpowerindia.com"
UA   = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0 Safari/537.36"

def clean(t):
    if not t: return ""
    return re.sub(r"\s+", " ", t).strip()

def num(t):
    return re.sub(r"[^\d.]", "", t)

pw = sync_playwright().start()
br = pw.chromium.launch(headless=True)
ctx = br.new_context(user_agent=UA, viewport={"width":1440,"height":900})
page = ctx.new_page()
page.goto(f"{BASE}/manpower.php", wait_until="networkidle", timeout=30000)
for i in range(1,8):
    page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {i/7})")
    page.wait_for_timeout(500)
html = page.content()
page.close(); ctx.close(); br.close(); pw.stop()

soup = BeautifulSoup(html, "html.parser")
for t in soup.find_all(["script","style","noscript"]): t.decompose()

records = []

# --- Percentage KPIs from lineWrapper ---
for line in soup.select(".lineWrapper"):
    label_el = line.select_one(".lineTextWrapper")
    value_el  = line.select_one(".textJumbo")
    if label_el and value_el:
        label = clean(label_el.get_text()).replace(clean(value_el.get_text()),"").strip()
        value = clean(value_el.get_text())
        records.append({
            "metric": label,
            "value": value,
            "unit": "%",
            "category": "Percentage KPI",
            "source": f"{BASE}/manpower.php"
        })

# --- Absolute headcounts from manpowerContainers ---
for card in soup.select(".manpowerContainers"):
    label_el = card.select_one("span.textDkGray.textNormal, span.textNormal")
    value_el  = card.select_one("span.textBold.textLargest.textDkGray, span.textLargest.textBold.textDkGray")
    pct_el    = card.select_one("span.textLarge.textLtGray, span.textLtGray.textLarge")
    if value_el:
        label = clean(label_el.get_text()) if label_el else ""
        value = clean(value_el.get_text()).replace(",","")
        pct   = clean(pct_el.get_text())   if pct_el   else ""
        if label and value:
            records.append({
                "metric": label,
                "value": value,
                "unit": "persons",
                "category": "Headcount",
                "source": f"{BASE}/manpower.php"
            })
            if pct:
                records.append({
                    "metric": label + " (% of population)",
                    "value": pct.strip("()"),
                    "unit": "%",
                    "category": "Headcount %",
                    "source": f"{BASE}/manpower.php"
                })

Path("data").mkdir(exist_ok=True)
out = Path("data/manpower.csv")
with open(out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["metric","value","unit","category","source"])
    w.writeheader()
    w.writerows(records)

print(f"Saved {len(records)} rows -> {out}")
for r in records:
    print(f"  [{r['category']:15s}] {r['metric']:45s} = {r['value']} {r['unit']}")
