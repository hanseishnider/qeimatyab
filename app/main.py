from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .cache import TTLCache
from .config import Settings
from .extractors import diagnose
from .fetcher import Fetcher, FetchError
from .pipeline import search_stream
from .search import make_provider

logging.basicConfig(level=logging.INFO)
BASE = Path(__file__).parent
VERSION = "0.3.0"


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = Settings.from_env()
    app.state.settings = s
    app.state.fetcher = Fetcher(s)
    app.state.provider = make_provider(s)
    app.state.cache = TTLCache(s.cache_ttl)
    yield
    await app.state.fetcher.aclose()


app = FastAPI(title="قیمت‌یاب", version=VERSION, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


def _stream(request: Request, q: str):
    st = request.app.state
    return search_stream(q.strip(), st.settings, st.provider, st.fetcher, st.cache)


@app.get("/", include_in_schema=False)
async def index():
    return FileResponse(BASE / "static" / "index.html")


@app.get("/sw.js", include_in_schema=False)
async def service_worker():
    # باید از ریشه سرو شود تا کل سایت را پوشش دهد
    return FileResponse(BASE / "static" / "sw.js", media_type="application/javascript")


BOT_PAGE = """<!doctype html><html lang="fa" dir="rtl"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>ربات قیمت‌یاب</title>
<body style="font-family:Tahoma,sans-serif;max-width:40rem;margin:2rem auto;padding:0 1rem;line-height:1.9">
<h1>ربات قیمت‌یاب (QimatyabBot)</h1>
<p>قیمت‌یاب هنگام جستجوی کاربر، صفحه محصول فروشگاه‌ها را یک‌بار می‌خواند تا قیمت و موجودی را کنار هم نشان دهد
و کاربر را برای خرید به خود فروشگاه بفرستد.</p>
<p>این ربات فایل <code>robots.txt</code> را رعایت می‌کند و تعداد درخواست‌ها را محدود نگه می‌دارد.
اگر نمی‌خواهید سایت شما خوانده شود، در robots.txt بنویسید:</p>
<pre dir="ltr">User-agent: QimatyabBot
Disallow: /</pre>
</body></html>"""


@app.get("/bot", include_in_schema=False)
async def bot_info():
    return HTMLResponse(BOT_PAGE)


SELFTEST_URLS = [
    "https://www.digikala.com/product/dkp-7614854/هدفون-بلوتوثی-مدل-ایرپاد-pro",
    "https://iphonechi.com/238-airpods5",
    "https://basalam.com/cat/digital/brand-هدفون-ایرپاد-اپل",
]


@app.get("/api/selftest", include_in_schema=False)
async def selftest(request: Request):
    """خلاصه‌ی فنی چند صفحه‌ی نمونه، همان‌طور که سرور می‌بیند. فقط برای عیب‌یابی؛ در لاگ هم نوشته می‌شود."""
    out = []
    for u in SELFTEST_URLS:
        try:
            page = await request.app.state.fetcher.fetch(u)
            d = {"status": "ok", **diagnose(page.html)}
        except FetchError as e:
            d = {"status": e.reason}
        d["url"] = u
        logging.getLogger("qimatyab").info("selftest %s", json.dumps(d, ensure_ascii=False))
        out.append(d)
    return out


@app.get("/api/health")
async def health():
    return {"status": "ok", "version": VERSION}


@app.get("/api/search")
async def search(request: Request, q: str = Query(..., min_length=2, max_length=100)):
    """نسخه غیر استریم (برای اپ موبایل و تست): همه نتایج مرتب‌شده بر اساس قیمت."""
    offers, stats, error = [], {}, None
    async for ev in _stream(request, q):
        if ev["type"] == "result":
            offers.append(ev["offer"])
        elif ev["type"] == "done":
            stats = ev["stats"]
        elif ev["type"] == "error":
            error = ev["message"]
    offers.sort(key=lambda o: o["price_toman"])
    return {"query": q, "offers": offers, "stats": stats, "error": error}


@app.get("/api/search/stream")
async def search_sse(request: Request, q: str = Query(..., min_length=2, max_length=100)):
    """Server-Sent Events: هر نتیجه به‌محض آماده شدن ارسال می‌شود."""

    async def gen():
        try:
            async for ev in _stream(request, q):
                if await request.is_disconnected():
                    break
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        except Exception:
            logging.exception("stream failed")
            yield 'data: {"type": "error", "message": "خطای داخلی سرور"}\n\n'

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
