"""
fetch.py - POLITE, LOGGED HTTP FETCHER
=====================================
Rules this fetcher enforces (compliance by design):
  1. Checks robots.txt before every request (supports * and $ wildcards).
  2. Waits at least `min_delay` seconds between requests to the same site
     (or the site's own Crawl-delay if larger).
  3. Sends an honest User-Agent that says who we are.
  4. If a site answers 403 (blocked) we STOP that site. We do not try to get around it.
  5. Every request is logged (url, status, time) and every page is saved raw (gzip),
     so parsing bugs can be fixed later without re-scraping.
"""
from __future__ import annotations

import gzip
import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

log = logging.getLogger("fetch")


class SiteBlocked(Exception):
    """Raised when a site refuses us (403). The caller must stop scraping that site."""


# --------------------------------------------------------------------------
# robots.txt (Google-style matching: '*' wildcard, '$' end anchor, longest rule wins)
# --------------------------------------------------------------------------
@dataclass
class Robots:
    rules: List[Tuple[bool, str]] = field(default_factory=list)  # (allow?, pattern)
    crawl_delay: Optional[float] = None

    @staticmethod
    def parse(text: str, agent: str = "*") -> "Robots":
        groups, current_agents, current_rules, delay = [], [], [], {}
        last_was_agent = False
        for raw in text.splitlines():
            line = raw.split("#", 1)[0].strip()
            if ":" not in line:
                continue
            key, val = [x.strip() for x in line.split(":", 1)]
            key = key.lower()
            if key == "user-agent":
                if not last_was_agent and current_agents:
                    groups.append((current_agents, current_rules))
                    current_agents, current_rules = [], []
                current_agents.append(val.lower())
                last_was_agent = True
                continue
            last_was_agent = False
            if key in ("allow", "disallow") and val:
                current_rules.append((key == "allow", val))
            elif key == "crawl-delay":
                for a in current_agents:
                    try:
                        delay[a] = float(val)
                    except ValueError:
                        pass
        if current_agents:
            groups.append((current_agents, current_rules))
        # Our agent has no specific group, so the '*' groups apply (merged).
        rules = [r for agents, rs in groups if "*" in agents for r in rs]
        return Robots(rules=rules, crawl_delay=delay.get("*"))

    @staticmethod
    def _to_regex(pattern: str) -> re.Pattern:
        anchored = pattern.endswith("$")
        p = re.escape(pattern.rstrip("$")).replace(r"\*", ".*")
        return re.compile("^" + p + ("$" if anchored else ""))

    def allowed(self, url: str) -> bool:
        u = urlparse(url)
        target = u.path + (("?" + u.query) if u.query else "")
        best_len, best_allow = -1, True
        for allow, pattern in self.rules:
            if self._to_regex(pattern).match(target):
                if len(pattern) > best_len or (len(pattern) == best_len and allow):
                    best_len, best_allow = len(pattern), allow
        return best_allow


# --------------------------------------------------------------------------
# Fetcher
# --------------------------------------------------------------------------
class PoliteFetcher:
    def __init__(self, user_agent: str, raw_dir: Path, min_delay: float = 5.0,
                 timeout: int = 30, max_retries: int = 3, db=None):
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": user_agent, "Accept-Language": "en"})
        self.raw_dir = Path(raw_dir)
        self.min_delay = min_delay
        self.timeout = timeout
        self.max_retries = max_retries
        self.db = db                                  # optional Storage, for fetch_log
        self._robots: Dict[str, Robots] = {}
        self._last_hit: Dict[str, float] = {}
        self.blocked_sites: set = set()

    # ---- helpers -----------------------------------------------------------
    def _robots_for(self, url: str) -> Robots:
        host = urlparse(url).netloc
        if host not in self._robots:
            try:
                r = self.session.get(f"https://{host}/robots.txt", timeout=self.timeout)
                self._robots[host] = Robots.parse(r.text) if r.status_code == 200 else Robots()
            except requests.RequestException:
                self._robots[host] = Robots()
            log.info("robots.txt loaded for %s (crawl-delay=%s)", host, self._robots[host].crawl_delay)
        return self._robots[host]

    def _wait_turn(self, host: str, delay: float):
        elapsed = time.time() - self._last_hit.get(host, 0)
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self._last_hit[host] = time.time()

    def _save_raw(self, portal: str, url: str, text: str) -> str:
        day = datetime.now().strftime("%Y-%m-%d")
        name = hashlib.sha1(url.encode()).hexdigest()[:16] + ".html.gz"
        path = self.raw_dir / portal / day / name
        path.parent.mkdir(parents=True, exist_ok=True)
        with gzip.open(path, "wt", encoding="utf-8") as f:
            f.write(text)
        return str(path)

    def _log(self, portal, url, status, note=""):
        log.info("[%s] %s %s %s", portal, status, url, note)
        if self.db is not None:
            self.db.log_fetch(portal, url, status, note)

    # ---- main entry point --------------------------------------------------
    def get(self, portal: str, url: str) -> Optional[Tuple[str, str]]:
        """Returns (html, raw_saved_path) or None. Raises SiteBlocked on 403."""
        host = urlparse(url).netloc
        if host in self.blocked_sites:
            raise SiteBlocked(host)

        robots = self._robots_for(url)
        if not robots.allowed(url):
            self._log(portal, url, "ROBOTS_DISALLOWED")
            return None
        delay = max(self.min_delay, robots.crawl_delay or 0)

        for attempt in range(1, self.max_retries + 1):
            self._wait_turn(host, delay)
            try:
                r = self.session.get(url, timeout=self.timeout)
            except requests.RequestException as exc:
                self._log(portal, url, "ERROR", f"attempt {attempt}: {exc.__class__.__name__}")
                time.sleep(delay * attempt)
                continue

            if r.status_code == 200:
                path = self._save_raw(portal, url, r.text)
                self._log(portal, url, 200)
                return r.text, path
            if r.status_code == 403:
                self._log(portal, url, 403, "site refused access -> stopping this site")
                self.blocked_sites.add(host)
                raise SiteBlocked(host)
            if r.status_code == 404:
                self._log(portal, url, 404)
                return None
            if r.status_code in (429, 500, 502, 503, 504):
                self._log(portal, url, r.status_code, f"retry {attempt}/{self.max_retries}")
                time.sleep(delay * 2 * attempt)        # back off and slow down
                continue
            self._log(portal, url, r.status_code)
            return None
        return None
