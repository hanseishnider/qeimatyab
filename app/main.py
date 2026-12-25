from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .cache import TTLCache
from .config import Settings
from .fetcher import Fetcher
from .pipeline import search_stream
from .search import make_provider

logging.basicConfig(level=logging.INFO)
BASE = Path(__file__).parent


@asynccontextmanager
async def lifespan(app: FastAPI):
    s = Settings.from_env()
    app.state.settings = s
    app.state.fetcher = Fetcher(s)
    app.state.provider = make_provider(s)
    app.state.cache = TTLCache(s.cache_ttl)
    yield
    await app.state.fetcher.aclose()


app = FastAPI(title="قیمت‌یاب", version="0.1.0", lifespan=lifespan)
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


@app.get("/api/health")
async def health():
    return {"status": "ok"}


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
