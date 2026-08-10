import re

path = r"d:\India Defence data\scraper.py"
content = open(path, encoding="utf-8").read()

# ---- Patch 1: Replace METRIC_SELECTORS ----
old1_start = '    METRIC_SELECTORS = ['
old1_end   = '        {"container": ".fact-box",          "name": ".fact-title",          "value": ".fact-number"},\n    ]'
idx_s = content.find(old1_start)
idx_e = content.find(old1_end) + len(old1_end)
assert idx_s != -1, "METRIC_SELECTORS start not found"
assert idx_e > idx_s, "METRIC_SELECTORS end not found"

new1 = """    # Site-specific selectors discovered from live warpowerindia.com HTML
    METRIC_SELECTORS = [
        # Category breakdown rows: Combat/666, Helos/976, etc.
        {"container": ".lineWrapper",        "name": ".lineTextWrapper",            "value": ".textJumbo"},
        # Individual asset cards: Su-30MKI / 260 units
        {"container": ".rightCol",           "name": ".textBold.textLarge.textWhite", "value": ".textJumbo"},
        # Homepage ataGlance plates
        {"container": ".plateItems",         "name": ".textNormal",                  "value": ".textBold.textJumbo"},
        # typeBalance blocks: Air Force/41
        {"container": ".typeBalanceWrapper", "name": ".textNormal",                  "value": ".textBold.textJumbo"},
    ]"""
content = content[:idx_s] + new1 + content[idx_e:]
print("Patch 1 OK")

# ---- Patch 2: Replace ARTICLE_SELECTORS ----
old2_start = '    ARTICLE_SELECTORS = ['
old2_end   = '        {"container": ".entry",               "title": ".entry-title",  "date": ".entry-date",                 "summary": ".entry-content p",       "link": "a", "img": "img"},\n    ]'
idx_s = content.find(old2_start)
idx_e = content.find(old2_end) + len(old2_end)
assert idx_s != -1, "ARTICLE_SELECTORS start not found"
assert idx_e > idx_s, "ARTICLE_SELECTORS end not found"

new2 = """    ARTICLE_SELECTORS = [
        # warpowerindia.com uses <a class="picTrans"> wrapping title + summary spans
        {"container": "a.picTrans",         "title": ".textBold.textLargest.textWhite",
         "date": None,   "summary": ".textLarge.textWhite",  "link": None,  "img": "img"},
        {"container": ".wrapperEntries",    "title": ".textBold.textLargest.textWhite",
         "date": None,   "summary": ".textLarge.textWhite",  "link": "a",   "img": "img"},
    ]"""
content = content[:idx_s] + new2 + content[idx_e:]
print("Patch 2 OK")

# ---- Patch 3: Insert fleet-heading parser before log.info in _metrics ----
old3 = '        log.info("  metrics: %d", len(results))\n        return results\n\n    @staticmethod\n    def _split_value_unit'
assert old3 in content, "metrics end marker not found: " + repr(old3[:80])
new3 = '''        # Also parse fleet-total headings: "Fleet Strength (Total Units): 2,430 Aircraft"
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
    def _split_value_unit'''
content = content.replace(old3, new3, 1)
print("Patch 3 OK")

# ---- Patch 4: Update _articles to handle picTrans pattern ----
old4 = '''    # -- articles -----------------------------------------------------------
    def _articles(self, soup, page_url):
        results, seen_urls = [], set()
        for sel in self.ARTICLE_SELECTORS:
            for card in soup.select(sel["container"]):
                t  = card.select_one(sel["title"])
                d  = card.select_one(sel["date"])
                s  = card.select_one(sel["summary"])
                l  = card.select_one(sel["link"])
                im = card.select_one(sel["img"])
                title   = clean_text(t.get_text())  if t  else ""
                date    = clean_text(d.get_text())   if d  else ""
                summary = clean_text(s.get_text())   if s  else ""
                url     = normalise_url(l.get("href","") if l else "", page_url) or page_url
                img_url = self._resolve_img(im, page_url) if im else ""
                if not title or url in seen_urls:
                    continue
                seen_urls.add(url)
                results.append(Article(title=title, date=date, summary=summary,
                                       url=url, image_url=img_url, source_url=page_url))
        log.info("  articles: %d", len(results))
        return results'''
assert old4 in content, "articles method not found"
new4 = '''    # -- articles -----------------------------------------------------------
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
        return results'''
content = content.replace(old4, new4, 1)
print("Patch 4 OK")

open(path, "w", encoding="utf-8").write(content)
print(f"Done. {content.count(chr(10))} lines.")
