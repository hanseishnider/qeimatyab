(() => {
  const $ = (s) => document.querySelector(s);
  const fmt = new Intl.NumberFormat("fa-IR");
  const el = {
    form: $("#form"), q: $("#q"), go: $("#go"), status: $("#status"), bar: $("#bar"), how: $("#how"),
    tools: $("#tools"), list: $("#results"), onlyStock: $("#onlyStock"), sort: $("#sort"),
    stats: $("#stats"), statsBody: $("#statsBody"), empty: $("#empty"), segs: document.querySelectorAll(".seg button"),
  };
  const state = { offers: [], source: null, running: false, pay: "all" };

  const STAT_LABELS = {
    ok: "پیشنهاد معتبر", no_price: "قیمت قابل‌اتکا در صفحه نبود", irrelevant: "کالای دیگر بود",
    robots: "ممنوع برای ربات (robots.txt)", timeout: "پاسخ ندادند", network: "خطای شبکه",
    not_html: "صفحه وب نبودند", unsafe_url: "آدرس نامعتبر", error: "خطای پردازش",
    http_403: "دسترسی رد شد (۴۰۳)", http_404: "صفحه پیدا نشد", http_429: "محدودیت تعداد درخواست",
    skipped_listing: "صفحه دسته‌بندی/جستجو (رد شد)", skipped_unrelated: "نتیجه نامرتبط موتور جستجو (رد شد)",
    skipped_other: "شبکه اجتماعی/سایت غیرفروشگاهی (رد شد)", timeout_total: "زمان کل جستجو تمام شد",
  };
  const SOURCE_LABELS = {
    jsonld: "داده ساختاریافته‌ی صفحه", meta: "متاتگ صفحه", json: "داده داخل صفحه", text: "متن صفحه",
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

  const tierRank = (o) => (o.store_tier === "بزرگ" ? 0 : o.store_tier ? 1 : 2);

  function visibleOffers() {
    let rows = state.offers.slice();
    if (state.pay === "inst") rows = rows.filter((o) => o.installments.available);
    if (el.onlyStock.checked) rows = rows.filter((o) => o.in_stock !== false);
    const mode = el.sort.value;
    return rows.sort((a, b) => {
      if (mode === "tier" && tierRank(a) !== tierRank(b)) return tierRank(a) - tierRank(b);
      return (mode === "desc" ? -1 : 1) * (a.price_toman - b.price_toman);
    });
  }

  function flagsFor(o, best) {
    const f = [];
    if (best) f.push(h("span", { class: "flag best" }, "ارزان‌ترین موجود"));
    if (o.store_tier) f.push(h("span", { class: "flag tier" }, o.store_tier === "بزرگ" ? "فروشگاه بزرگ" : o.store_tier));
    const inst = o.installments;
    if (inst.providers.length) f.push(h("span", { class: "flag inst" }, "اقساط: " + inst.providers.join("، ")));
    else if (inst.available) f.push(h("span", { class: "flag" }, "اقساط در صفحه ذکر شده"));
    if (o.in_stock === true) f.push(h("span", { class: "flag ok" }, "موجود"));
    if (o.in_stock === false) f.push(h("span", { class: "flag out" }, "ناموجود"));
    if (o.verified) f.push(h("span", { class: "flag ok", title: "همین عدد در متن صفحه فروشنده هم دیده شد" }, "✓ قیمت با صفحه تطبیق دارد"));
    else if (o.price_confidence === "low") f.push(h("span", { class: "flag", title: "از متن صفحه خوانده شده، داده ساختاریافته نبود" }, "قیمت از متن صفحه"));
    return f;
  }

  function sourceLine(o) {
    let path = "";
    try { const u = new URL(o.url); path = decodeURIComponent(u.pathname); } catch (e) { path = ""; }
    if (path.length > 38) path = path.slice(0, 38) + "…";
    const parts = [h("span", {}, "منبع: " + (SOURCE_LABELS[o.price_source] || "صفحه") + " · "),
      h("a", { href: o.url, target: "_blank", rel: "noopener noreferrer nofollow" }, o.domain + path)];
    if (o.checked_at) {
      const t = new Date(o.checked_at);
      if (!isNaN(t)) parts.push(h("span", {}, " · بررسی‌شده " + t.toLocaleTimeString("fa-IR", { hour: "2-digit", minute: "2-digit" })));
    }
    return h("p", { class: "src" }, parts);
  }

  function row(o, best) {
    return h("li", { class: "row" + (best ? " best" : "") },
      h("div", { class: "info" },
        h("div", { class: "who" }, h("span", { class: "store" }, o.store_name), h("span", { class: "domain" }, o.domain)),
        h("p", { class: "title" }, o.title),
        h("div", { class: "flags" }, flagsFor(o, best)),
        o.store_address ? h("p", { class: "addr" }, "نشانی: " + o.store_address) : null,
        sourceLine(o)),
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

  function showEmpty(title, tips) {
    el.empty.replaceChildren(h("h2", {}, title), tips.length ? h("ul", {}, tips.map((t) => h("li", {}, t))) : null);
    el.empty.hidden = false;
  }

  function finish() {
    state.running = false;
    el.go.disabled = false;
    el.bar.hidden = true;
    if (state.source) { state.source.close(); state.source = null; }
  }

  function onDone(m) {
    const stats = m.stats || {};
    const blocked = (stats.http_403 || 0) + (stats.robots || 0);
    if (m.found) {
      setStatus(`${fmt.format(m.found)} پیشنهاد از ${fmt.format(m.checked)} صفحه پیدا شد.`);
    } else if (m.no_search_results) {
      setStatus("");
      showEmpty("صفحه محصولی پیدا نشد", [
        "عبارت را ساده‌تر یا با نام برند و مدل بنویسید (مثلاً «گوشی سامسونگ A56»).",
        "اگر موتور جستجو موقتاً محدود شده، چند دقیقه بعد دوباره امتحان کنید.",
      ]);
    } else {
      setStatus("");
      const tips = ["نام برند و مدل را دقیق‌تر بنویسید."];
      if (blocked >= m.checked / 2) tips.unshift("بیشتر فروشگاه‌ها دسترسی ربات را رد کردند.");
      showEmpty("قیمت قابل‌اتکایی پیدا نشد", tips);
    }
    const lines = Object.entries(stats).map(([k, v]) => `${STAT_LABELS[k] || k}: ${fmt.format(v)}`);
    const bad = (m.failed || []).map((f) => `${f.domain}${f.path || ""} (${STAT_LABELS[f.reason] || f.reason})`);
    const text = [lines.join(" · "), bad.length ? "صفحه‌های ناموفق: " + bad.join("، ") : ""].filter(Boolean).join("\n");
    if (text) { el.statsBody.textContent = text; el.stats.hidden = false; }
    finish();
  }

  function start(query) {
    if (state.source) state.source.close();
    state.offers = [];
    state.running = true;
    render();
    el.how.hidden = true;
    el.empty.hidden = true;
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
        setStatus(`${fmt.format(m.done)} از ${fmt.format(m.total)} صفحه خوانده شد · ${fmt.format(m.found)} پیشنهاد`);
      } else if (m.type === "done") onDone(m);
      else if (m.type === "error") { setStatus(m.message, true); finish(); }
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
  document.querySelectorAll(".chip").forEach((c) => c.addEventListener("click", () => {
    el.q.value = c.textContent.trim();
    start(el.q.value);
  }));
  el.segs.forEach((b) => b.addEventListener("click", () => {
    state.pay = b.dataset.pay;
    el.segs.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    render();
  }));
  [el.onlyStock, el.sort].forEach((c) => c.addEventListener("change", render));

  const initial = new URLSearchParams(location.search).get("q");
  if (initial) { el.q.value = initial; start(initial); }
})();
