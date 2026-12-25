from bs4 import BeautifulSoup

from app.extractors import extract_offer
from app.installments import detect_installments
from app.normalize import parse_price, relevance, to_toman

JSONLD_PAGE = """
<html lang="fa"><head>
<meta property="og:site_name" content="فروشگاه نمونه">
<script type="application/ld+json">
{"@context":"https://schema.org","@type":"Product","name":"گوشی موبایل سامسونگ Galaxy A56 128GB",
 "image":"https://x.ir/a.jpg",
 "offers":{"@type":"Offer","price":"۳۸٬۵۰۰٬۰۰۰","priceCurrency":"IRT","availability":"https://schema.org/InStock"}}
</script></head>
<body><img src="/logo/snapppay.png" alt="اسنپ‌پی"><p>پرداخت اقساطی با دیجی‌پی</p></body></html>
"""

IRR_PAGE = """<script type="application/ld+json">
{"@type":"Product","name":"هدفون","offers":{"@type":"Offer","price":"1200000","priceCurrency":"IRR",
"availability":"OutOfStock"}}</script>"""

META_PAGE = """<head><meta property="product:price:amount" content="2,450,000">
<meta property="og:title" content="کیبورد مکانیکی"><meta property="product:availability" content="in stock"></head>"""

TEXT_PAGE = "<body><h1>موس بی‌سیم</h1><p>قیمت: ۵۶۰٬۰۰۰ تومان</p></body>"

LISTING = """<script type="application/ld+json">[
{"@type":"Product","name":"a","offers":{"price":"10000"}},{"@type":"Product","name":"b","offers":{"price":"20000"}},
{"@type":"Product","name":"c","offers":{"price":"30000"}},{"@type":"Product","name":"d","offers":{"price":"40000"}}]</script>"""

ADDRESS_PAGE = """<script type="application/ld+json">[
{"@type":"Store","name":"موبایل‌سرا","address":{"@type":"PostalAddress","streetAddress":"خیابان ولیعصر","addressLocality":"تهران"}},
{"@type":"Product","name":"گوشی","offers":{"price":5000000,"priceCurrency":"IRT"}}]</script>"""


def test_parse_price():
    assert parse_price("۳۸٬۵۰۰٬۰۰۰") == 38_500_000
    assert parse_price("1,250,000 تومان") == 1_250_000
    assert parse_price("12500000.00") == 12_500_000
    assert parse_price("abc") is None and parse_price(0) is None


def test_to_toman():
    assert to_toman(1_200_000, "IRR") == (120_000, True)
    assert to_toman(1_200_000, "IRT") == (1_200_000, True)
    assert to_toman(1_200_000, None) == (1_200_000, False)
    assert to_toman(500, "IRT")[0] is None


def test_jsonld_with_installments():
    o = extract_offer(JSONLD_PAGE, "https://www.shop.ir/p/1")
    assert o.price_toman == 38_500_000 and o.price_confidence == "high"
    assert o.in_stock is True and o.store_name == "فروشگاه نمونه" and o.domain == "shop.ir"
    assert o.installments.available and set(o.installments.providers) == {"اسنپ‌پی", "دیجی‌پی"}
    assert o.installments.confidence == "high"


def test_irr_converted_and_out_of_stock():
    o = extract_offer(IRR_PAGE, "https://a.ir/x")
    assert o.price_toman == 120_000 and o.in_stock is False


def test_meta_fallback():
    o = extract_offer(META_PAGE, "https://b.ir/x")
    assert o.price_toman == 2_450_000 and o.price_source == "meta"
    assert o.price_confidence == "medium" and o.in_stock is True and o.title == "کیبورد مکانیکی"


def test_text_fallback_low_confidence():
    o = extract_offer(TEXT_PAGE, "https://c.ir/x")
    assert o.price_toman == 560_000 and o.price_confidence == "low" and o.title == "موس بی‌سیم"


def test_listing_page_skipped_and_empty_page():
    assert extract_offer(LISTING, "https://d.ir/cat") is None
    assert extract_offer("<html><body>سلام</body></html>", "https://d.ir/") is None


def test_store_address():
    o = extract_offer(ADDRESS_PAGE, "https://e.ir/p")
    assert o.store_address == "خیابان ولیعصر، تهران"


def test_generic_installment_only_low():
    inst = detect_installments(BeautifulSoup("<p>امکان خرید اقساطی</p>", "lxml"))
    assert inst.available and inst.providers == [] and inst.confidence == "low"
    assert not detect_installments(BeautifulSoup("<p>سلام</p>", "lxml")).available


def test_relevance():
    q = "گوشی سامسونگ A56"
    assert relevance(q, "گوشی موبایل سامسونگ Galaxy A56 128GB") == 1.0
    assert relevance(q, "گوشی موبایل سامسونگ Galaxy A36") == 0.0
    assert relevance(q, "قاب گوشی اپل") < 0.6
