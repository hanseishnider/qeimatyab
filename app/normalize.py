"""نرمال‌سازی متن فارسی، قیمت و محاسبه ارتباط نتیجه با عبارت جستجو."""
from __future__ import annotations

import re

_PERSIAN = "۰۱۲۳۴۵۶۷۸۹"
_ARABIC = "٠١٢٣٤٥٦٧٨٩"
_TABLE = {ord(c): str(i) for i, c in enumerate(_PERSIAN)}
_TABLE.update({ord(c): str(i) for i, c in enumerate(_ARABIC)})
_TABLE.update({ord("٬"): ",", ord("٫"): "."})

STOPWORDS = {
    "خرید", "قیمت", "فروش", "و", "با", "در", "برای", "از", "یک", "مدل",
    "اقساطی", "اصل", "اورجینال", "the", "a", "buy", "price", "for", "and",
}


def to_en_digits(s: str) -> str:
    return s.translate(_TABLE)


def norm_text(s: str) -> str:
    s = to_en_digits(s or "")
    s = s.replace("ي", "ی").replace("ك", "ک")
    s = s.replace("\u200c", " ").replace("\u200f", "").replace("\u200e", "")
    return re.sub(r"\s+", " ", s.lower()).strip()


def tokenize(s: str) -> list[str]:
    return re.findall(r"[^\W_]+", norm_text(s))


def parse_price(value) -> float | None:
    """'۱٬۲۵۰٬۰۰۰' یا '1,250,000' یا 12500000.0 را به عدد تبدیل می‌کند."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if value > 0 else None
    s = to_en_digits(str(value))
    s = re.sub(r"[^\d.,]", "", s)
    if not s:
        return None
    if s.count(".") > 1:
        s = s.replace(".", "")
    s = s.replace(",", "")
    try:
        n = float(s)
    except ValueError:
        return None
    return n if n > 0 else None


def to_toman(amount: float, currency: str | None) -> tuple[int | None, bool]:
    """(قیمت به تومان، آیا واحد پول صریحاً مشخص بود). واحد نامشخص = تومان فرض می‌شود."""
    cur = (currency or "").strip().upper()
    if cur in {"IRR", "RIAL", "RIALS", "ریال"}:
        toman, known = amount / 10, True
    elif cur in {"IRT", "TOMAN", "TOMANS", "تومان"}:
        toman, known = amount, True
    else:
        toman, known = amount, False
    if toman < 1000:
        return None, known
    return int(round(toman)), known


# واژه‌های هم‌ارز (فارسی/انگلیسی/املاهای مختلف). هر گروه یعنی «هر کدام باشد، یکی حساب می‌شود».
ALIAS_GROUPS = [
    {"سامسونگ", "samsung"}, {"اپل", "apple"}, {"شیائومی", "شیایومی", "xiaomi", "mi"},
    {"هوآوی", "هواوی", "huawei"}, {"ایسوس", "asus"}, {"لنوو", "lenovo"}, {"سونی", "sony"},
    {"الجی", "lg"}, {"نوکیا", "nokia"}, {"موتورولا", "motorola"}, {"ایسر", "acer"}, {"اچ پی", "hp"},
    {"ایرپاد", "ایرپادز", "airpods", "airpod"}, {"آیفون", "ایفون", "iphone"},
    {"گلکسی", "galaxy"}, {"مکبوک", "macbook"}, {"آیپد", "ایپد", "ipad"},
    {"گوشی", "موبایل", "گوشی‌موبایل", "mobile", "phone", "smartphone"},
    {"لپتاپ", "لپ‌تاپ", "laptop", "notebook"}, {"هدفون", "headphone", "headphones"},
    {"ایرفون", "earphone", "earphones", "earbuds"}, {"هندزفری", "handsfree"},
    {"اسپیکر", "speaker"}, {"تلویزیون", "تی‌وی", "tv", "television"}, {"تبلت", "tablet"},
    {"ساعت", "watch"}, {"پاوربانک", "powerbank"}, {"شارژر", "charger"}, {"کیبورد", "keyboard"},
    {"ماوس", "موس", "mouse"}, {"دوربین", "camera"}, {"پلیاستیشن", "playstation", "ps5", "ps4"},
    {"ایکسباکس", "xbox"}, {"یخچال", "refrigerator", "fridge"}, {"جاروبرقی", "vacuum"},
    {"بیسیم", "wireless"}, {"بلوتوث", "بلوتوثی", "bluetooth"}, {"هوشمند", "smart"},
    {"پرو", "pro"}, {"مکس", "max"}, {"الترا", "اولترا", "ultra"}, {"پلاس", "plus"}, {"مینی", "mini"},
]
_ALIAS = {}
for _g in ALIAS_GROUPS:
    for _w in _g:
        _ALIAS.setdefault(_w, set()).update(_g)

# املاهای چندکلمه‌ای که باید یکی شوند (بعد از norm_text)
_COMPOUNDS = {
    "لپ تاپ": "لپتاپ", "ال جی": "الجی", "مک بوک": "مکبوک", "ایکس باکس": "ایکسباکس",
    "پلی استیشن": "پلیاستیشن", "پاور بانک": "پاوربانک", "ایر پاد": "ایرپاد", "ایر پادز": "ایرپادز",
    "هند زفری": "هندزفری", "ای پد": "آیپد", "آی پد": "آیپد", "آی فون": "آیفون", "ای فون": "آیفون",
    "گوشی موبایل": "گوشی", "تی وی": "تیوی", "اچ پی": "hp",
}


def canon_text(s: str) -> str:
    t = norm_text(s)
    for a, b in _COMPOUNDS.items():
        t = t.replace(a, b)
    return t


def canon_tokens(s: str) -> list[str]:
    return re.findall(r"[^\W_]+", canon_text(s))


def merge_model_tokens(words: list[str]) -> list[str]:
    """['a','56'] -> ['a56'] ؛ تا «A 56» و «A56» یکی شوند. فقط حرف‌های لاتین ۱ تا ۲ کاراکتری."""
    out: list[str] = []
    i = 0
    while i < len(words):
        w = words[i]
        if (i + 1 < len(words) and re.fullmatch(r"[a-z]{1,2}", w)
                and re.fullmatch(r"\d{1,3}", words[i + 1])):
            out.append(w + words[i + 1])
            i += 2
        else:
            out.append(w)
            i += 1
    return out


def relevance(query: str, text: str) -> float:
    """
    نسبت کلمات مهم جستجو که در متن هستند. واژه‌های هم‌ارز (سامسونگ=samsung) و
    «A 56» با «A56» یکی حساب می‌شوند. کلمه‌های عددی (مدل/ظرفیت) حتماً باید در متن باشند.
    """
    q = [t for t in merge_model_tokens(canon_tokens(query)) if t not in STOPWORDS]
    if not q:
        return 1.0
    words = canon_tokens(text)
    bag = set(words) | set(merge_model_tokens(words))
    joined = "".join(words)

    def present(tok: str) -> bool:
        if tok in bag:
            return True
        if any(a in bag for a in _ALIAS.get(tok, ())):
            return True
        return len(tok) >= 3 and any(ch.isdigit() for ch in tok) and tok in joined

    for tok in q:
        if any(ch.isdigit() for ch in tok) and not present(tok):
            return 0.0
    return sum(present(t) for t in q) / len(q)


def query_variants(query: str) -> list[str]:
    """نسخه‌های مختلف عبارت جستجو برای موتور جستجو: اصلی، مدل جدا/چسبیده، معادل انگلیسی."""
    base = re.sub(r"\s+", " ", to_en_digits(query)).strip()
    out = [base]
    merged = re.sub(r"\b([A-Za-z]{1,2})\s+(\d{1,3})\b", r"\1\2", base)
    spaced = re.sub(r"\b([A-Za-z]{1,2})(\d{1,3})\b", r"\1 \2", base)
    for x in (merged, spaced):
        if x not in out:
            out.append(x)
    # معادل انگلیسی کلمات برند/دسته
    words = canon_text(base).split()
    en = []
    changed = False
    for w in words:
        latin = sorted(a for a in _ALIAS.get(w, ()) if re.fullmatch(r"[a-z0-9]+", a))
        if latin and not re.fullmatch(r"[a-z0-9]+", w):
            en.append(latin[0] if latin[0] not in ("mi",) else w)
            changed = True
        else:
            en.append(w)
    if changed:
        candidate = " ".join(en)
        if candidate not in out:
            out.append(candidate)
    return out[:3]
