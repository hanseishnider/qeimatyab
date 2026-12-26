(() => {
  const $ = (s) => document.querySelector(s);
  const fmt = new Intl.NumberFormat("fa-IR");
  const el = {
    form: $("#form"), q: $("#q"), go: $("#go"), status: $("#status"), bar: $("#bar"),
    tools: $("#tools"), list: $("#results"), onlyInst: $("#onlyInst"), onlyStock: $("#onlyStock"),
    sort: $("#sort"), stats: $("#stats"), statsBody: $("#statsBody"),
  };
  const state = { offers: [], source: null, running: false };

  const STAT_LABELS = {
    ok: "پیشنهاد معتبر", no_price: "بدون قیمت قابل‌خواندن", irrelevant: "نامرتبط با جستجو",
    robots: "ممنوع برای ربات (robots.txt)", http_403: "دسترسی رد شد (۴۰۳)", http_404: "صفحه پیدا نشد", http_429: "محدودیت تعداد درخواست", timeout: "پاسخ ندادند", network: "خطای شبکه",
    not_html: "صفحه وب نبودند", unsafe_url: "آدرس نامعتبر", error: "خطای پردازش",
  };

  // ساخت DOM به‌جای innerHTML: محتوای سایت‌ها هرگز به‌عنوان HTML اجرا نمی‌شود
  function h(tag, attrs = {}, ...kids) {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v == null || v === false) continue;
      k === "class" ? (n.className = v) : n.setAttribute(k, v);
    }
    for (const c of kids.flat()) if (c != null) n.append(c);
    return n;
  }

  function visibleOffers() {
    let rows = state.offers.slice();
    if (el.onlyInst.checked) rows = rows.filter((o) => o.installments.available);
    if (el.onlyStock.checked) rows = rows.filter((o) => o.in_stock !== false);
    const dir = el.sort.value === "desc" ? -1 : 1;
    return rows.sort((a, b) => (a.price_toman - b.price_toman) * dir);
  }

  function flagsFor(o, best) {
    const f = [];
    if (best) f.push(h("span", { class: "flag best" }, "ارزان‌ترین"));
    const inst = o.installments;
    if (inst.available) {
      const label = inst.providers.length ? "اقساطی: " + inst.providers.join("، ") : "احتمالاً اقساطی";
      f.push(h("span", { class: "flag inst", title: "تشخیص خودکار؛ در فروشگاه تأیید کنید" }, label));
    }
    if (o.in_stock === false) f.push(h("span", { class: "flag out" }, "ناموجود"));
    if (o.in_stock === true) f.push(h("span", { class: "flag" }, "موجود"));
    if (o.price_confidence === "low") f.push(h("span", { class: "flag", title: "قیمت از متن صفحه حدس زده شده" }, "قیمت تقریبی"));
    return f;
  }

  function row(o, best) {
    return h("li", { class: "row" + (best ? " best" : "") },
      h("div", { class: "info" },
        h("div", { class: "who" }, h("span", { class: "store" }, o.store_name), h("span", { class: "domain" }, o.domain)),
        h("p", { class: "title" }, o.title),
        h("div", { class: "flags" }, flagsFor(o, best)),
        o.store_address ? h("p", { class: "addr" }, "نشانی: " + o.store_address) : null),
      h("div", { class: "buy" },
        h("strong", { class: "price" }, fmt.format(o.price_toman), h("small", {}, " تومان")),
        h("a", { class: "go", href: o.url, target: "_blank", rel: "noopener noreferrer nofollow" }, "مشاهده در فروشگاه")));
  }

  function render() {
    const rows = visibleOffers();
    const inStock = rows.filter((o) => o.in_stock !== false);
    const min = inStock.length ? Math.min(...inStock.map((o) => o.price_toman)) : null;
    let bestMarked = false;
    el.list.replaceChildren(...rows.map((o) => {
      const best = !bestMarked && o.in_stock !== false && o.price_toman === min;
      if (best) bestMarked = true;
      return row(o, best);
    }));
  }

  function setStatus(text, isError = false) {
    el.status.textContent = text;
    el.status.classList.toggle("error", isError);
  }

  function finish() {
    state.running = false;
    el.go.disabled = false;
    el.bar.hidden = true;
    if (state.source) { state.source.close(); state.source = null; }
  }

  function start(query) {
    if (state.source) state.source.close();
    state.offers = [];
    state.running = true;
    render();
    el.tools.hidden = true;
    el.stats.hidden = true;
    el.go.disabled = true;
    el.bar.hidden = false;
    el.bar.firstElementChild.style.width = "0";
    setStatus("در حال جستجو…");
    history.replaceState(null, "", "?q=" + encodeURIComponent(query));

    const es = new EventSource("/api/search/stream?q=" + encodeURIComponent(query));
    state.source = es;
    es.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.type === "status") setStatus(m.message);
      else if (m.type === "result") { state.offers.push(m.offer); el.tools.hidden = false; render(); }
      else if (m.type === "progress") {
        el.bar.firstElementChild.style.width = (m.done / m.total * 100) + "%";
        setStatus(`${fmt.format(m.done)} از ${fmt.format(m.total)} صفحه بررسی شد · ${fmt.format(m.found)} پیشنهاد`);
      } else if (m.type === "done") {
        const blocked = ((m.stats || {}).http_403 || 0) + ((m.stats || {}).robots || 0);
        if (m.found) {
          setStatus(`${fmt.format(m.found)} پیشنهاد از ${fmt.format(m.checked)} صفحه پیدا شد.`);
        } else if (m.no_search_results) {
          setStatus("موتور جستجو چیزی برنگرداند (شاید موقتاً محدود شده). چند دقیقه بعد دوباره امتحان کنید.");
        } else if (m.checked && blocked >= m.checked / 2) {
          setStatus("بیشتر فروشگاه‌ها دسترسی ربات را رد کردند، برای همین قیمتی خوانده نشد.");
        } else {
          setStatus("پیشنهادی با قیمت قابل‌خواندن پیدا نشد. نام برند و مدل را دقیق‌تر بنویسید.");
        }
        const lines = Object.entries(m.stats || {}).map(([k, v]) => `${STAT_LABELS[k] || k}: ${fmt.format(v)}`);
        const bad = (m.failed || []).map((f) => `${f.domain}${f.path || ""} (${STAT_LABELS[f.reason] || f.reason})`);
        const text = [lines.join(" · "), bad.length ? "سایت‌های ناموفق: " + bad.join("، ") : ""].filter(Boolean).join("\n");
        if (text) { el.statsBody.textContent = text; el.stats.hidden = false; }
        finish();
      } else if (m.type === "error") { setStatus(m.message, true); finish(); }
    };
    es.onerror = () => {
      if (state.running) { setStatus("ارتباط با سرور قطع شد. دوباره تلاش کنید.", true); finish(); }
    };
  }

  el.form.addEventListener("submit", (e) => {
    e.preventDefault();
    const q = el.q.value.trim();
    if (q.length >= 2) start(q);
  });
  [el.onlyInst, el.onlyStock, el.sort].forEach((c) => c.addEventListener("change", render));

  const initial = new URLSearchParams(location.search).get("q");
  if (initial) { el.q.value = initial; start(initial); }
})();
