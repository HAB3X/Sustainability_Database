/* Sustainability Database - shared script (theme toggle, print, search).
   The search data lives in search-index.js, which build.py generates. */
(function () {
  "use strict";

  var root = document.body.getAttribute("data-root") || "";

  // Built-in icons, so they work even if the icon font fails to load.
  var SUN = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><circle cx="12" cy="12" r="4.5" fill="currentColor"/>' +
    '<g stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M12 2v2M12 20v2M2 12h2M20 12h2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></g></svg>';
  var MOON = '<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true" focusable="false"><path fill="currentColor" d="M20.5 14.6A8.5 8.5 0 0 1 9.4 3.5a8.5 8.5 0 1 0 11.1 11.1Z"/></svg>';

  // ---------- Sortable tables ----------
  // Any table header with data-sort becomes a button that sorts by that column.
  [].forEach.call(document.querySelectorAll("table.dir-table"), function (table) {
    var body = table.tBodies[0];
    [].forEach.call(table.querySelectorAll("th[data-sort]"), function (th) {
      var b = document.createElement("button");
      b.type = "button";
      b.textContent = th.textContent;
      th.textContent = "";
      th.appendChild(b);
      b.addEventListener("click", function () {
        var key = th.getAttribute("data-sort");
        var dir = th.getAttribute("aria-sort") === "ascending" ? "descending" : "ascending";
        if (key === "grade" && !th.hasAttribute("aria-sort")) { dir = "descending"; }
        [].forEach.call(table.querySelectorAll("th[data-sort]"), function (o) { o.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", dir);
        var rows = [].slice.call(body.rows);
        rows.sort(function (a, b2) {
          var x = a.getAttribute("data-" + key) || "", y = b2.getAttribute("data-" + key) || "", d;
          var byName = (a.getAttribute("data-name") || "").localeCompare(b2.getAttribute("data-name") || "");
          if (key === "grade") {
            x = +x; y = +y;
            if (!x || !y) { return x === y ? byName : (x ? -1 : 1); } // unrated always last
            d = x - y;
          } else { d = x.localeCompare(y); }
          if (!d) { return byName; }
          return dir === "ascending" ? d : -d;
        });
        rows.forEach(function (r) { body.appendChild(r); });
      });
    });
  });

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
        ? SUN + '<span class="sr-only"> Light mode</span>'
        : MOON + '<span class="sr-only"> Dark mode</span>';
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

  // ---------- Menu on phones and tablets ----------
  var menuBtn = document.getElementById("menu-toggle");
  if (menuBtn) {
    var header = document.querySelector(".site-header");
    menuBtn.addEventListener("click", function () {
      var open = header.classList.toggle("nav-open");
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && header.classList.contains("nav-open")) {
        header.classList.remove("nav-open"); menuBtn.setAttribute("aria-expanded", "false"); menuBtn.focus();
      }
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

    var status = document.getElementById("search-status");
    if (status) { status.textContent = matches.length ? matches.length + " results" : "No results found"; }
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
      if (m.page.grade) {
        var g = document.createElement("span");
        g.className = "grade small grade-" + m.page.grade.toLowerCase();
        g.textContent = m.page.grade;
        g.setAttribute("aria-label", "rated " + m.page.grade);
        g.style.marginRight = "0.5rem";
        g.style.verticalAlign = "-6px";
        a.appendChild(g);
      }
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
