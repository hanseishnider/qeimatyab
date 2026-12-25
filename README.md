# قیمت‌یاب (نسخه ۰.۱)

مقایسه‌ی قیمت، موجودی و امکان خرید اقساطی یک کالا در فروشگاه‌های سراسر وب (نه فقط چند فروشگاه بزرگ).
بک‌اند پایتونی (FastAPI) + صفحه وب فارسی قابل نصب روی گوشی (PWA). همان API بعداً برای اپ موبایل هم استفاده می‌شود.

## اجرا روی کامپیوتر (Python 3.11 یا بالاتر)
```bash
python3 -m venv .venv
source .venv/bin/activate        # ویندوز: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
cp .env.example .env             # ویندوز: copy .env.example .env
python run.py
```
بعد باز کنید: http://127.0.0.1:8000 — مستندات API: `/docs`

## انتشار آنلاین
فایل `render.yaml` برای سرویس Render آماده است (Blueprint). راهنمای قدم‌به‌قدم در گفتگو داده شده است.

## تست
```bash
pip install -r requirements-dev.txt
pytest
```

## API
- `GET /api/search?q=...` — همه نتایج در یک پاسخ JSON
- `GET /api/search/stream?q=...` — استریم SSE (صفحه وب از این استفاده می‌کند)
- `GET /api/health` — سلامت سرویس

## ساختار
`app/pipeline.py` جریان اصلی، `app/search/` منابع جستجو، `app/fetcher.py` دریافت امن،
`app/extractors/` استخراج قیمت (jsonld ← meta ← text)، `app/installments.py` تشخیص اقساط،
`app/static/` صفحه وب و فایل‌های PWA.

## محدودیت‌های شناخته‌شده
- اقساط و آدرس فروشگاه تشخیص خودکار و احتمالی است.
- صفحاتی که قیمت را فقط با جاوااسکریپت می‌سازند «بدون قیمت» شمرده می‌شوند (راه‌حل: Playwright در نسخه ۲).
- سایت‌هایی که ربات را مسدود کرده‌اند یا در robots.txt ممنوع کرده‌اند رد می‌شوند.
- DuckDuckGo ممکن است در حجم بالا محدود کند؛ برای استفاده جدی SearXNG یا Brave را تنظیم کنید.

## نقشه راه
v0.2: adapter پلتفرم‌ها، Playwright، لیست دستی فروشگاه‌ها · v0.3: تاریخچه قیمت و هشدار · v0.4: اپ موبایل
