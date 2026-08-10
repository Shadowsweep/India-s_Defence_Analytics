"""
Inspect the detailed asset card HTML on droneforce.php and airpower.php
to map every field for the PowerBI-ready extractor.
"""
from playwright.sync_api import sync_playwright
from bs4 import BeautifulSoup

pages_to_check = [
    "https://www.warpowerindia.com/droneforce.php",
    "https://www.warpowerindia.com/airpower.php",
]

pw = sync_playwright().start()
br = pw.chromium.launch(headless=True)
ctx = br.new_context(user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/125.0.0.0",
                     viewport={"width":1440,"height":900})

for url in pages_to_check:
    page = ctx.new_page()
    page.goto(url, wait_until="networkidle", timeout=30000)
    for i in range(1, 6):
        page.evaluate(f"window.scrollTo(0, document.body.scrollHeight * {i/5})")
        page.wait_for_timeout(700)
    html = page.content()
    page.close()

    soup = BeautifulSoup(html, "html.parser")
    for t in soup.find_all(["script","style","noscript"]): t.decompose()

    print(f"\n{'='*70}")
    print(f"PAGE: {url}")
    print(f"{'='*70}")

    # Find all mainCol blocks (each is one asset card)
    cards = soup.find_all("div", class_="mainCol")
    print(f"Found {len(cards)} mainCol cards\n")

    for i, card in enumerate(cards[:3]):   # show first 3 cards
        print(f"--- Card {i+1} ---")
        # Print full raw HTML of card (truncated)
        raw = str(card)[:2000]
        print(raw)
        print()

ctx.close(); br.close(); pw.stop()
