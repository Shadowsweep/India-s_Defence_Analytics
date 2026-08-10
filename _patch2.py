"""
Patch scraper.py: replace generic CSS selectors with site-specific ones
discovered from live HTML inspection of warpowerindia.com
"""

OLD_METRICS = '''    # CSS selectors -- specific to generic, first match wins per element
    METRIC_SELECTORS = [
        {"container": ".counter-box",       "name": ".counter-title,h4,h3", "value": ".counter,.count,.number"},
        {"container": ".stat-box",          "name": ".stat-label,.label",   "value": ".stat-value,.value"},
        {"container": ".kpi-card",          "name": ".kpi-label",           "value": ".kpi-value"},
        {"container": ".info-box",          "name": ".info-box-text",       "value": ".info-box-number"},
        {"container": "[class*=\'counter\']", "name": "h4,h3,p",              "value": "[class*=\'count\'],[class*=\'number\']"},
        {"container": "[class*=\'stat\']",    "name": ".label,p",             "value": ".value,[class*=\'num\']"},
        {"container": ".fact-box",          "name": ".fact-title",          "value": ".fact-number"},
    ]

    ARTICLE_SELECTORS = [
        {"container": "article",              "title": "h1,h2,h3,h4",  "date": "time,.date,.post-date",       "summary": "p,.excerpt,.summary",    "link": "a", "img": "img"},
        {"container": ".post",                "title": ".post-title",   "date": ".post-date",                  "summary": ".post-excerpt",          "link": "a.post-link", "img": "img"},
        {"container": ".card",                "title": ".card-title",   "date": ".card-date",                  "summary": ".card-text,.card-body p","link": "a", "img": ".card-img-top"},
        {"container": ".news-item",           "title": "h3,h4",         "date": ".date",                       "summary": "p",                      "link": "a", "img": "img"},
        {"container": "[class*=\'article\']",   "title": "h2,h3",         "date": "[class*=\'date\']",             "summary": "p",                      "link": "a", "img": "img"},
        {"container": "[class*=\'blog\']",      "title": "h2,h3",         "date": "[class*=\'date\']",             "summary": "p",                      "link": "a", "img": "img"},
        {"container": ".entry",               "title": ".entry-title",  "date": ".entry-date",                 "summary": ".entry-content p",       "link": "a", "img": "img"},
    ]'''

NEW_METRICS = '''    # -----------------------------------------------------------------------
    # Site-specific selectors for warpowerindia.com (discovered from live HTML)
    # -----------------------------------------------------------------------

    METRIC_SELECTORS = [
        # Category breakdown rows: div.lineWrapper holds label + jumbo number
        {"container": ".lineWrapper",            "name": ".lineTextWrapper",            "value": ".textJumbo"},
        # Individual asset cards: rightCol holds unit count + name
        {"container": ".rightCol",               "name": ".textBold.textLarge.textWhite,.textBold.textLarger.textWhite", "value": ".textJumbo"},
        # Homepage ataGlance plates
        {"container": ".plateItems",             "name": ".textNormal",                 "value": ".textBold.textJumbo"},
        # typeBalanceWrapper blocks (Air Force: 41, etc.)
        {"container": ".typeBalanceWrapper",     "name": ".textNormal",                 "value": ".textBold.textJumbo"},
        # pulseContainers (percentage dominance panels)
        {"container": ".pulseContainers",        "name": ".textWhite",                  "value": ".textNormal"},
    ]

    ARTICLE_SELECTORS = [
        # Site uses <a class="picTrans"> wrapper with span titles inside
        {"container": "a.picTrans",              "title": ".textBold.textLargest.textWhite,.textBold.textLarger.textWhite",
         "date": "",  "summary": ".textLarge.textWhite,.textNormal.textWhite",
         "link": "a.picTrans",  "img": "img"},
        # Fallback: any anchor wrapping a bold jumbo span
        {"container": ".wrapperEntries",         "title": ".textBold.textLargest.textWhite",
         "date": "",  "summary": ".textLarge.textWhite",
         "link": "a",  "img": "img"},
    ]'''

OLD_ARTICLES = '''    # -- articles -----------------------------------------------------------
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

NEW_ARTICLES = '''    # -- articles -----------------------------------------------------------
    def _articles(self, soup, page_url):
        results, seen_urls = [], set()
        for sel in self.ARTICLE_SELECTORS:
            for card in soup.select(sel["container"]):
                t  = card.select_one(sel["title"])   if sel["title"]   else None
                d  = card.select_one(sel["date"])    if sel.get("date") else None
                s  = card.select_one(sel["summary"]) if sel.get("summary") else None
                # For picTrans the card itself is the <a> link
                if card.name == "a":
                    l_href = card.get("href", "")
                else:
                    l_el = card.select_one(sel["link"]) if sel.get("link") else None
                    l_href = l_el.get("href","") if l_el else ""
                im = card.select_one(sel["img"]) if sel.get("img") else None

                title   = clean_text(t.get_text()) if t else ""
                date    = clean_text(d.get_text()) if d else ""
                summary = clean_text(s.get_text()) if s else ""
                url     = normalise_url(l_href, page_url) or page_url
                img_url = self._resolve_img(im, page_url) if im else ""
                if not title or url in seen_urls:
                    continue
                seen_urls.add(url)
                results.append(Article(title=title, date=date, summary=summary,
                                       url=url, image_url=img_url, source_url=page_url))
        log.info("  articles: %d", len(results))
        return results'''

# Also need a smarter metrics extractor that handles the Fleet Strength h3
OLD_METRICS_METHOD = '''    # -- metrics ------------------------------------------------------------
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
        log.info("  metrics: %d", len(results))
        return results'''

NEW_METRICS_METHOD = '''    # -- metrics ------------------------------------------------------------
    def _metrics(self, soup, page_url):
        results, seen = [], set()

        # 1. Selector-based extraction (category breakdowns, asset counts, plates)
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

        # 2. Fleet-total headings: "Fleet Strength (Total Units): 2,430 Aircraft"
        import re as _re
        for h in soup.find_all(["h2","h3","h4"]):
            txt = clean_text(h.get_text())
            m = _re.search(r":\s*([\d,]+)\s+(\w[\w\s]*?)$", txt)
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
        return results'''

path = r"d:\India Defence data\scraper.py"
content = open(path, encoding="utf-8").read()

# Apply all three patches
assert OLD_METRICS in content,       "OLD_METRICS not found!"
assert OLD_ARTICLES in content,      "OLD_ARTICLES not found!"
assert OLD_METRICS_METHOD in content,"OLD_METRICS_METHOD not found!"

content = content.replace(OLD_METRICS, NEW_METRICS)
content = content.replace(OLD_ARTICLES, NEW_ARTICLES)
content = content.replace(OLD_METRICS_METHOD, NEW_METRICS_METHOD)

open(path, "w", encoding="utf-8").write(content)
print(f"All 3 patches applied — {content.count(chr(10))} lines total")
