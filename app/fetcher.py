"""دریافت امن صفحات: robots.txt، محدودیت هم‌زمانی، جلوگیری از SSRF، سقف حجم."""
from __future__ import annotations

import asyncio
import ipaddress
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import httpx

from .config import Settings

MAX_BYTES = 2_000_000
MAX_REDIRECTS = 4
BOT_TOKEN = "QimatyabBot"


class FetchError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class FetchResult:
    url: str
    html: str


class Fetcher:
    def __init__(self, s: Settings):
        self.s = s
        self.client = httpx.AsyncClient(
            timeout=httpx.Timeout(s.fetch_timeout),
            headers={
                "User-Agent": s.user_agent,
                "Accept": "text/html,application/xhtml+xml",
                "Accept-Language": "fa,en;q=0.7",
            },
            follow_redirects=False,
        )
        self._sem = asyncio.Semaphore(s.concurrency)
        self._host_sems: dict[str, asyncio.Semaphore] = {}
        self._robots: dict[str, RobotFileParser | None] = {}
        self._public: dict[str, bool] = {}

    async def aclose(self) -> None:
        await self.client.aclose()

    async def _is_public(self, host: str) -> bool:
        if host in self._public:
            return self._public[host]
        try:
            ok = ipaddress.ip_address(host).is_global
        except ValueError:
            try:
                infos = await asyncio.get_running_loop().getaddrinfo(host, None)
                ok = all(ipaddress.ip_address(i[4][0]).is_global for i in infos)
            except OSError:
                ok = False
        self._public[host] = ok
        return ok

    async def _allowed(self, url: str) -> bool:
        p = urlparse(url)
        origin = f"{p.scheme}://{p.netloc}"
        if origin not in self._robots:
            rp: RobotFileParser | None = None
            try:
                r = await self.client.get(f"{origin}/robots.txt", follow_redirects=True)
                if r.status_code == 200:
                    rp = RobotFileParser()
                    rp.parse(r.text.splitlines())
            except httpx.HTTPError:
                rp = None
            self._robots[origin] = rp
        rp = self._robots[origin]
        return True if rp is None else rp.can_fetch(BOT_TOKEN, url)

    async def fetch(self, url: str) -> FetchResult:
        current = url
        try:
            for _ in range(MAX_REDIRECTS):
                p = urlparse(current)
                if p.scheme not in {"http", "https"} or not p.hostname:
                    raise FetchError("unsafe_url")
                if not await self._is_public(p.hostname):
                    raise FetchError("unsafe_url")
                if self.s.respect_robots and not await self._allowed(current):
                    raise FetchError("robots")

                host_sem = self._host_sems.setdefault(p.hostname, asyncio.Semaphore(2))
                async with self._sem, host_sem:
                    async with self.client.stream("GET", current) as r:
                        if r.is_redirect:
                            current = urljoin(current, r.headers.get("location", ""))
                            continue
                        if r.status_code >= 400:
                            raise FetchError(f"http_{r.status_code}")
                        ctype = r.headers.get("content-type", "")
                        if ctype and "html" not in ctype.lower():
                            raise FetchError("not_html")
                        buf = bytearray()
                        async for chunk in r.aiter_bytes():
                            buf += chunk
                            if len(buf) > MAX_BYTES:
                                break
                        return FetchResult(current, _decode(bytes(buf), ctype))
            raise FetchError("too_many_redirects")
        except httpx.TimeoutException as e:
            raise FetchError("timeout") from e
        except httpx.HTTPError as e:
            raise FetchError("network") from e


def _decode(data: bytes, content_type: str) -> str:
    charset = "utf-8"
    if "charset=" in content_type.lower():
        charset = content_type.lower().split("charset=")[-1].split(";")[0].strip() or "utf-8"
    try:
        return data.decode(charset, errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")
