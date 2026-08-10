NEW_ROBOTS = r'''class RobotsChecker:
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
        return self._delay'''

path = r"d:\India Defence data\scraper.py"
content = open(path, encoding="utf-8").read()
assert "PLACEHOLDER_ROBOTS" in content, "Placeholder missing!"
content = content.replace("PLACEHOLDER_ROBOTS", NEW_ROBOTS)
open(path, "w", encoding="utf-8").write(content)
print(f"Patched OK — {content.count(chr(10))} lines total")
