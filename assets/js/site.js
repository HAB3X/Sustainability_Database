/* Sustainability Database - shared script (theme toggle, print, search).
   The search data lives in search-index.js, which build.py generates. */
(function () {
  "use strict";

  var root = document.body.getAttribute("data-root") || "";

  // ---------- Theme ----------
  // The page head picks the starting theme (saved choice, else the device setting).
  function setTheme(theme, save) {
    document.documentElement.setAttribute("data-theme", theme);
    if (save) {
      try { localStorage.setItem("sd-theme", theme); } catch (e) { /* storage unavailable */ }
    }
    var btn = document.getElementById("theme-toggle");
    if (btn) {
      btn.innerHTML = theme === "dark"
        ? '<i class="fas fa-sun" aria-hidden="true"></i><span class="sr-only"> Light mode</span>'
        : '<i class="fas fa-moon" aria-hidden="true"></i><span class="sr-only"> Dark mode</span>';
      btn.setAttribute("title", theme === "dark" ? "Switch to light mode" : "Switch to dark mode");
    }
  }

  var current = document.documentElement.getAttribute("data-theme") || "light";
  setTheme(current, false);

  var toggle = document.getElementById("theme-toggle");
  if (toggle) {
    toggle.addEventListener("click", function () {
      var now = document.documentElement.getAttribute("data-theme");
      setTheme(now === "dark" ? "light" : "dark", true);
    });
  }

  var printBtn = document.getElementById("print-page");
  if (printBtn) {
    printBtn.addEventListener("click", function () { window.print(); });
  }

  // ---------- Search ----------
  var input = document.getElementById("search-input");
  var list = document.getElementById("search-results");
  var pages = [];
  if (!input || !list) { return; }

  // Load the search index only when it is first needed.
  var loading = false, waiting = [];
  function loadIndex(done) {
    if (window.SEARCH_INDEX) { pages = window.SEARCH_INDEX; if (done) { done(); } return; }
    if (done) { waiting.push(done); }
    if (loading) { return; }
    loading = true;
    var s = document.createElement("script");
    s.src = root + "assets/js/search-index.js";
    s.onload = function () {
      pages = window.SEARCH_INDEX || [];
      waiting.splice(0).forEach(function (fn) { fn(); });
    };
    document.head.appendChild(s);
  }
  input.addEventListener("focus", function () { loadIndex(); });

  function norm(s) { return (s || "").toString().toLowerCase(); }

  function score(page, terms) {
    var title = norm(page.title);
    var hay = [page.title, page.ticker, page.sector, page.type, (page.tags || []).join(" "), page.summary, page.flags].map(norm).join(" ");
    var total = 0;
    for (var i = 0; i < terms.length; i++) {
      var t = terms[i];
      if (hay.indexOf(t) === -1) { return 0; }
      if (title.indexOf(t) === 0) { total += 10; }
      else if (title.indexOf(t) !== -1) { total += 6; }
      else if (norm(page.ticker) === t) { total += 8; }
      else { total += 1; }
    }
    return total;
  }

  function render() {
    var q = norm(input.value).trim();
    list.innerHTML = "";
    if (q.length < 2) { return; }
    var terms = q.split(/\s+/);
    var matches = pages
      .map(function (p) { return { page: p, s: score(p, terms) }; })
      .filter(function (m) { return m.s > 0; })
      .sort(function (a, b) { return b.s - a.s || a.page.title.localeCompare(b.page.title); })
      .slice(0, 12);

    if (matches.length === 0) {
      var none = document.createElement("li");
      none.className = "no-results";
      none.textContent = "No results found.";
      list.appendChild(none);
      return;
    }

    matches.forEach(function (m) {
      var li = document.createElement("li");
      var a = document.createElement("a");
      a.href = root + m.page.url;
      var title = document.createElement("span");
      title.textContent = m.page.title;
      var meta = document.createElement("span");
      meta.className = "result-meta";
      meta.textContent = [m.page.type, m.page.sector].filter(Boolean).join(" · ");
      a.appendChild(title);
      a.appendChild(meta);
      li.appendChild(a);
      list.appendChild(li);
    });
  }

  input.addEventListener("input", function () { loadIndex(render); render(); });
  input.addEventListener("keydown", function (e) {
    if (e.key === "Enter") {
      var first = list.querySelector("a");
      if (first) { window.location.href = first.href; }
    } else if (e.key === "Escape") {
      input.value = "";
      render();
    }
  });

  // Support links such as directory.html?q=coal
  try {
    var params = new URLSearchParams(window.location.search);
    var initial = params.get("q");
    if (initial) { input.value = initial; loadIndex(render); }
  } catch (e) { /* older browser */ }
})();
