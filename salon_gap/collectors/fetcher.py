"""Fetch layer.

`Fetcher` is the seam between the agents and the network. Two implementations:

  * HttpFetcher   — real HTTP (stdlib urllib) with sane timeouts / limits
  * FixtureFetcher— serves saved pages from ``data/fixtures/<slug>/`` so the
                    whole pipeline runs offline (tests, demos, CI)

Agents only ever talk to a `Fetcher`, never to the network directly.
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict

USER_AGENT = (
    "Mozilla/5.0 (compatible; SalonGapBot/1.0; +https://github.com/zerahlabs/Digital-gap-detect)"
)


@dataclass
class FetchResult:
    ok: bool
    url: str
    status: int = 0
    body: str = ""
    content_type: str = ""
    error: str = ""
    elapsed_ms: int = 0

    @property
    def html(self) -> str:
        return self.body if "html" in self.content_type or self.body.lstrip().startswith(
            ("<!doctype", "<html", "<!DOCTYPE")
        ) else ""


@dataclass
class Fetcher:
    """Base fetcher. Subclasses implement `fetch`."""

    cache: Dict[str, FetchResult] = field(default_factory=dict)

    def fetch(self, url: str) -> FetchResult:  # pragma: no cover - interface
        raise NotImplementedError

    def get(self, url: str) -> FetchResult:
        if url in self.cache:
            return self.cache[url]
        try:
            res = self.fetch(url)
        except Exception as exc:  # defensive: never let one fetch kill an audit
            res = FetchResult(ok=False, url=url, error=str(exc))
        self.cache[url] = res
        return res

    # -- helpers -------------------------------------------------------
    def head(self, url: str) -> FetchResult:
        return self.get(url)


class HttpFetcher(Fetcher):
    """Real network fetcher (stdlib urllib, no external deps)."""

    def __init__(self, timeout: int = 8, max_bytes: int = 1_500_000):
        super().__init__()
        self.timeout = timeout
        self.max_bytes = max_bytes

    def fetch(self, url: str) -> FetchResult:
        import time

        if url and not url.startswith(("http://", "https://")):
            url = "https://" + url
        req = urllib.request.Request(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,*/*;q=0.8",
                "Accept-Language": "en-IN,en;q=0.9",
            },
        )
        started = time.time()
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                raw = resp.read(self.max_bytes)
                ctype = resp.headers.get("Content-Type", "")
                charset = "utf-8"
                m = re.search(r"charset=([\w-]+)", ctype)
                if m:
                    charset = m.group(1)
                body = raw.decode(charset, errors="replace")
                return FetchResult(
                    ok=200 <= resp.status < 400,
                    url=url,
                    status=resp.status,
                    body=body,
                    content_type=ctype,
                    elapsed_ms=int((time.time() - started) * 1000),
                )
        except urllib.error.HTTPError as e:
            return FetchResult(
                ok=False, url=url, status=e.code, error=f"HTTP {e.code}",
                elapsed_ms=int((time.time() - started) * 1000),
            )
        except Exception as e:
            return FetchResult(
                ok=False, url=url, error=type(e).__name__ + ": " + str(e)[:200],
                elapsed_ms=int((time.time() - started) * 1000),
            )


class FixtureFetcher(Fetcher):
    """Serves saved pages from a fixtures directory.

    Layout::

        data/fixtures/<slug>/
            manifest.json      # maps url/role -> file
            site.html
            robots.txt
            sitemap.xml
            instagram.html     (optional)

    Manifest format::

        { "pages": { "<url-or-path>": "<file>" }, "meta": {...} }

    Unmapped URLs resolve by normalising the path to ``<host>_<path>.html``
    and fall back to ``site.html`` for the salon's own domain.
    """

    def __init__(self, root: Path | str, shared_root: Path | str | None = None):
        super().__init__()
        self.root = Path(root)
        self.shared_root = Path(shared_root) if shared_root else None
        self.manifest: Dict[str, Dict[str, str]] = {}
        mf = self.root / "manifest.json"
        if mf.exists():
            self.manifest = json.loads(mf.read_text(encoding="utf-8")).get("pages", {})
        if self.shared_root:
            smf = self.shared_root / "manifest.json"
            if smf.exists():
                shared_pages = json.loads(smf.read_text(encoding="utf-8")).get("pages", {})
                # shared mappings sit below outlet-specific ones
                self.manifest = {**shared_pages, **self.manifest}

    @staticmethod
    def _norm(url: str) -> str:
        u = url.strip().lower()
        u = re.sub(r"^https?://", "", u)
        u = re.sub(r"[?#].*$", "", u)
        return u.rstrip("/")

    def fetch(self, url: str) -> FetchResult:
        norm = self._norm(url)
        # 1. exact manifest match
        fname = self.manifest.get(url) or self.manifest.get(norm)
        # 2. path-only / suffix match
        if not fname:
            path = re.sub(r"^https?://[^/]+", "", norm)
            fname = self.manifest.get(path)
        if not fname:
            for k, v in self.manifest.items():
                if k.startswith("/") and norm.endswith(k):
                    fname = v
                    break
        candidates = []
        if fname:
            candidates.append(self.root / fname)
        # 3. slugified fallback
        slug = re.sub(r"[^a-z0-9]+", "_", norm).strip("_")[:80]
        candidates.append(self.root / f"{slug}.html")
        # 4. generic HTML fallback — but never for .txt/.xml resources
        #    (a missing llms.txt/robots.txt must read as missing)
        if not norm.endswith((".txt", ".xml")):
            candidates.append(self.root / "site.html")

        for base in (self.root, self.shared_root):
            if base is None:
                continue
            for c in candidates:
                resolved = base / c.name
                if resolved.exists():
                    ctype = "text/plain" if resolved.suffix in (".txt", ".xml") else "text/html"
                    return FetchResult(
                        ok=True, url=url, status=200,
                        body=resolved.read_text(encoding="utf-8", errors="replace"),
                        content_type=ctype,
                    )
        return FetchResult(ok=False, url=url, status=404, error="fixture not found")
