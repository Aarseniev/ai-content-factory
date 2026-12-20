"""Opens a link the owner gave and takes the article text out of it. Only public web pages."""

import ipaddress
import re
import socket
from urllib.parse import urljoin, urlsplit

import httpx2
import trafilatura

from . import config

AGENT = {"User-Agent": "content-factory/1.0"}
MOST = 2_000_000
LONGEST = 14_000  # characters of one source that Claude reads


class Unusable(Exception):
    """Trying again will not help. The message is for people."""


class Later(Exception):
    """A problem that may be gone in a few minutes."""


def allowed(url: str) -> None:
    """Refuses addresses inside the own network, so a link can not be used to read the server itself."""
    try:
        p = urlsplit(url)
        port = p.port
    except ValueError as e:
        raise Unusable(f"This is not a web link: {url[:120]}") from e
    if p.scheme not in ("http", "https") or not p.hostname:
        raise Unusable(f"This is not a web link: {url[:120]}")
    if config.PLAIN_WEB:
        return
    if port not in (None, 80, 443):
        raise Unusable(f"This link uses an unusual port: {url[:120]}")
    try:
        found = {a[4][0] for a in socket.getaddrinfo(p.hostname, port or 443)}
    except (OSError, UnicodeError) as e:
        raise Unusable(f"This website was not found: {p.hostname}") from e
    if not all(ipaddress.ip_address(a).is_global for a in found):
        raise Unusable(f"This link does not lead to a public website: {p.hostname}")


def download(url: str, most: int = MOST, kinds: tuple[str, ...] = ("text/", "application/xhtml")) -> tuple[bytes, str]:
    with httpx2.Client(headers=AGENT, timeout=30) as web:
        for _ in range(5):
            allowed(url)
            try:
                with web.stream("GET", url) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location", ""))
                        continue
                    if r.status_code == 429 or r.status_code >= 500:
                        raise Later(f"The website answered with error {r.status_code}: {urlsplit(url).hostname}")
                    if r.status_code != 200:
                        raise Unusable(f"The page could not be opened (error {r.status_code}): {url[:120]}")
                    kind = r.headers.get("content-type", "").lower()
                    if not kind.startswith(kinds):
                        raise Unusable(f"This link has the wrong type of content: {url[:120]}")
                    data = bytearray()
                    for part in r.iter_bytes():
                        data += part
                        if len(data) > most:
                            raise Unusable(f"This file is too large: {url[:120]}")
                    return bytes(data), kind
            except httpx2.HTTPError as e:
                raise Later(f"The website did not answer: {urlsplit(url).hostname}") from e
    raise Unusable(f"This link leads in circles: {url[:120]}")


def tidy(text: str) -> str:
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t\xa0]+", " ", text)).strip()[:LONGEST]


def read(url: str) -> dict[str, str]:
    data, kind = download(url)
    if kind.startswith("text/plain"):
        title, text = url, data.decode("utf-8", "replace")
    else:
        doc = trafilatura.bare_extraction(data, url=url, with_metadata=True, include_comments=False, favor_precision=True)
        title, text = (doc.title or url, doc.text or "") if doc else (url, "")
    text = tidy(text)
    if len(text) < 200:
        raise Unusable(f"There is no article text on this page: {url[:120]}")
    return {"url": url, "title": title[:200], "text": text}
