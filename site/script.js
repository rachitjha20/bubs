/* Bubs site: navigation, reveals, the orchestration diagram, team groups, the company-mode run,
   expandable sections, FAQ and copy buttons. Vanilla JS, no dependencies.
   The page is complete and readable without this file: every animated state starts "finished". */
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)");
  var each = function (list, fn) { Array.prototype.forEach.call(list, fn); };
  var $ = function (sel, ctx) { return (ctx || document).querySelector(sel); };
  var $$ = function (sel, ctx) { return (ctx || document).querySelectorAll(sel); };
  var hasIO = "IntersectionObserver" in window;

  /* ---------------------------------------------------------------- old links to the evaluation rounds
     The rounds moved from the home page to /evals/ (26 Dec 2026). A home-page link such as #evals-round5
     goes to the same place on the new page. */
  var moved = "ev-m ev-what ev-not ev-owasp evals-round-2 ev-r2 ev-m2 ev-d ev-e ev-bugs ev-what2 ev-not2 evals-by-model ev-r3 ev-what3 ev-not3 evals-round4 ev-r4 ev-what4 ev-not4 evals-round5 ev-r5 ev-what5 ev-not5 testing ev-t ev-tm ev-untested ev-run".split(" ");
  if (location.hash && document.getElementById("at-a-glance") && moved.indexOf(location.hash.slice(1)) !== -1) {
    location.replace("evals/" + location.hash);
  }

  /* The install steps for each platform and the team's groups moved to their own pages (27 Dec 2026). */
  var movedHome = {"install": "i-antigravity i-bubs-app i-chatgpt i-claude-ai i-cline i-codex i-copilot i-cursor i-gemini-cli i-windsurf", "team": "p-core p-eng p-growth p-lead p-ops p-product p-strategy t-core t-eng t-growth t-lead t-ops t-product t-strategy"};
  if (location.hash && document.getElementById("at-a-glance")) {
    for (var page in movedHome) {
      if (movedHome[page].split(" ").indexOf(location.hash.slice(1)) !== -1) { location.replace(page + "/" + location.hash); break; }
    }
  }

  /* ---------------------------------------------------------------- navigation */
  var nav = $(".nav");
  var onScroll = function () { if (nav) nav.classList.toggle("scrolled", window.scrollY > 12); };
  window.addEventListener("scroll", onScroll, { passive: true });
  window.requestAnimationFrame(onScroll);

  var toggle = $(".nav-toggle");
  var menu = document.getElementById("nav-menu");
  if (toggle && menu) {
    var setOpen = function (open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Close" : "Menu";
      menu.classList.toggle("open", open);
    };
    toggle.addEventListener("click", function () { setOpen(toggle.getAttribute("aria-expanded") !== "true"); });
    menu.addEventListener("click", function (e) { if (e.target.closest("a")) setOpen(false); });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") { setOpen(false); toggle.focus(); }
    });
    window.matchMedia("(min-width: 900px)").addEventListener("change", function (m) { if (m.matches) setOpen(false); });
  }

  /* ---------------------------------------------------------------- scroll reveals, staggered among siblings */
  var reveals = $$(".reveal");
  each(reveals, function (el) {
    var sibs = Array.prototype.filter.call(el.parentNode.children, function (c) { return c.classList.contains("reveal"); });
    var i = sibs.indexOf(el);
    if (i > 0) el.style.setProperty("--rd", Math.min(i, 6) * 80 + "ms");
  });
  if (hasIO && !reduce.matches) {
    var rio = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (en.isIntersecting) { en.target.classList.add("in"); rio.unobserve(en.target); }
      });
    }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
    each(reveals, function (el) { rio.observe(el); });
  } else {
    each(reveals, function (el) { el.classList.add("in"); });
  }

  /* ---------------------------------------------------------------- Fig. 1: one request, start to verified */
  (function () {
    var fig = document.getElementById("flow");
    if (!fig) return;
    var items = $$("[data-on]", fig);
    var acts = $$("[data-act]", fig);
    var rets = $$(".f-ret", fig);
    var caps = $$(".run li", fig);
    var LAST = 10;
    /* how long each step holds, in ms; step n shows everything with data-on <= n */
    var hold = [500, 1100, 1500, 1300, 1150, 1150, 1150, 1150, 1700, 1500, 4200];
    /* which caption line each step belongs to */
    var capOf = [0, 1, 2, 3, 4, 4, 4, 4, 5, 6, 7];
    var step = 0, timer = null, visible = false;

    var render = function (n) {
      step = n;
      fig.setAttribute("data-step", String(n));
      each(items, function (el) { el.classList.toggle("on", Number(el.getAttribute("data-on")) <= n); });
      each(acts, function (el) {
        var list = el.getAttribute("data-act").split(" ").map(Number);
        el.classList.toggle("act", list.indexOf(n) !== -1);
      });
      each(rets, function (el) { el.classList.toggle("flowing", n === 8); });
      var c = capOf[n];
      each(caps, function (li) {
        var k = Number(li.getAttribute("data-k"));
        li.classList.toggle("cur", k === c);
        li.classList.toggle("past", k < c);
        if (k === c) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
      });
    };
    var schedule = function () {
      window.clearTimeout(timer);
      if (!visible || step >= LAST) return; /* plays once and stays on the verified result */
      timer = window.setTimeout(function () {
        render(step + 1);
        schedule();
      }, hold[step]);
    };
    var finished = function () {
      fig.classList.remove("anim");
      fig.classList.add("no-anim");
      render(LAST);
      each(caps, function (li) { li.classList.remove("cur"); li.classList.add("past"); li.removeAttribute("aria-current"); });
    };

    if (reduce.matches || !hasIO) { finished(); return; }

    fig.classList.add("anim");
    render(0);
    new IntersectionObserver(function (entries) {
      visible = entries[0].isIntersecting;
      if (visible) schedule(); else window.clearTimeout(timer);
    }, { threshold: 0.25 }).observe(fig);

    /* if the person turns reduced motion on mid-visit, stop and show the finished drawing */
    reduce.addEventListener("change", function (m) { if (m.matches) { window.clearTimeout(timer); finished(); } });
  })();

  /* ---------------------------------------------------------------- the team: Captain + six groups as tabs */
  (function () {
    var tabs = Array.prototype.slice.call($$('#team [role="tab"]'));
    if (!tabs.length) return;
    each($$("#team .panel"), function (p) {
      each($$(".roles li", p), function (li, i) { li.style.setProperty("--i", i); });
    });
    var select = function (tab, focus) {
      tabs.forEach(function (t) {
        var on = t === tab;
        var panel = document.getElementById(t.getAttribute("aria-controls"));
        t.setAttribute("aria-selected", on ? "true" : "false");
        t.tabIndex = on ? 0 : -1;
        if (!panel) return;
        panel.hidden = !on;
        panel.classList.remove("show");
        if (on && !reduce.matches) { void panel.offsetWidth; panel.classList.add("show"); }
      });
      if (focus) tab.focus();
    };
    tabs.forEach(function (t, i) {
      t.addEventListener("click", function () { select(t, false); });
      t.addEventListener("keydown", function (e) {
        var n = null;
        if (e.key === "ArrowRight" || e.key === "ArrowDown") n = (i + 1) % tabs.length;
        else if (e.key === "ArrowLeft" || e.key === "ArrowUp") n = (i - 1 + tabs.length) % tabs.length;
        else if (e.key === "Home") n = 0;
        else if (e.key === "End") n = tabs.length - 1;
        if (n !== null) { e.preventDefault(); select(tabs[n], true); }
      });
    });
    var start = tabs.filter(function (t) { return t.getAttribute("aria-selected") === "true"; })[0] || tabs[0];
    select(start, false);
    $("#team .panel.show") && $("#team .panel.show").classList.remove("show");
  })();

  /* ---------------------------------------------------------------- Company mode: the real run, stage by stage */
  (function () {
    var fig = document.getElementById("company-run");
    if (!fig) return;
    var stages = $$(".stage", fig);
    var rows = $$(".ledger tbody tr", fig);
    var fill = $(".rl-fill", fig);
    var cur = 0, timer = null;

    var show = function (n) {
      cur = n;
      each(stages, function (b) {
        var s = Number(b.getAttribute("data-stage"));
        b.classList.toggle("reached", s <= n);
        b.classList.toggle("cur", s === n);
        b.setAttribute("aria-pressed", s === n ? "true" : "false");
      });
      each(rows, function (r) {
        var s = Number(r.getAttribute("data-stage"));
        r.classList.toggle("reached", s <= n);
        r.classList.toggle("cur", s === n);
      });
      if (fill) fill.style.setProperty("--p", String(n / 4));
      fig.classList.toggle("complete", n >= 4);
    };
    var play = function (from) {
      window.clearTimeout(timer);
      var n = from;
      var tick = function () {
        show(n);
        if (n < 4) { n += 1; timer = window.setTimeout(tick, 1700); }
      };
      tick();
    };

    each(stages, function (b) {
      b.addEventListener("click", function () { window.clearTimeout(timer); show(Number(b.getAttribute("data-stage"))); });
    });

    if (reduce.matches || !hasIO) { show(4); return; }

    fig.classList.add("anim-run");
    show(0);
    var io = new IntersectionObserver(function (entries) {
      if (entries[0].isIntersecting) { io.disconnect(); window.setTimeout(function () { play(1); }, 400); }
    }, { threshold: 0.35 });
    io.observe(fig);
  })();

  /* ---------------------------------------------------------------- expandable sections: jobs + install */
  var animDetails = function (d) {
    var sum = d.querySelector("summary");
    if (!sum) return;
    d.classList.add("is-anim");
    sum.addEventListener("click", function (e) {
      if (reduce.matches || !d.animate) return; /* native toggle */
      e.preventDefault();
      var body = Array.prototype.filter.call(d.children, function (c) { return c !== sum; });
      if (d._busy) return;
      d._busy = true;
      var closing = d.open;
      var start = d.offsetHeight;
      if (!closing) d.open = true;
      var end = closing ? sum.offsetHeight : d.scrollHeight;
      d.style.overflow = "hidden";
      var a = d.animate([{ height: start + "px" }, { height: end + "px" }], { duration: 380, easing: "cubic-bezier(.2,.7,.2,1)" });
      if (!closing) body.forEach(function (b) { b.animate([{ opacity: 0, transform: "translateY(-6px)" }, { opacity: 1, transform: "none" }], { duration: 380, delay: 60, fill: "backwards" }); });
      a.onfinish = function () {
        if (closing) d.open = false;
        d.style.overflow = "";
        d._busy = false;
      };
    });
  };
  each($$(".job details, details.inst"), animDetails);

  /* install index: open a platform when its link is used, and mark the one in view */
  var idx = $$(".inst-index a");
  each(idx, function (a) {
    a.addEventListener("click", function () {
      var d = document.getElementById(a.getAttribute("href").slice(1));
      if (d && d.tagName === "DETAILS") d.open = true;
    });
  });
  if (location.hash) {
    var target = document.getElementById(location.hash.slice(1));
    if (target && target.tagName === "DETAILS") target.open = true;
  }
  if (hasIO && idx.length) {
    var byId = {};
    each(idx, function (a) { byId[a.getAttribute("href").slice(1)] = a.parentNode; });
    var iio = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        each(idx, function (a) { a.parentNode.classList.remove("cur"); });
        if (byId[en.target.id]) byId[en.target.id].classList.add("cur");
      });
    }, { rootMargin: "-15% 0px -80% 0px" });
    each($$("details.inst"), function (d) { iio.observe(d); });
  }

  /* ---------------------------------------------------------------- FAQ: open in the HTML; first open here */
  each($$(".q"), function (btn, i) {
    var panel = document.getElementById(btn.getAttribute("aria-controls"));
    if (!panel) return;
    var set = function (open) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      panel.classList.toggle("closed", !open);
    };
    set(i === 0);
    btn.addEventListener("click", function () { set(btn.getAttribute("aria-expanded") !== "true"); });
  });

  /* ---------------------------------------------------------------- commands that scroll sideways can be reached by keyboard */
  var SCROLL_LABEL = "Command, scrolls sideways";
  var markScrollers = function () {
    each($$(".cmd pre"), function (pre) {
      var scrolls = pre.scrollWidth > pre.clientWidth + 1;
      var ours = pre.getAttribute("aria-label") === SCROLL_LABEL;
      if (scrolls && !pre.hasAttribute("tabindex")) { pre.tabIndex = 0; pre.setAttribute("aria-label", SCROLL_LABEL); }
      else if (!scrolls && ours) { pre.tabIndex = -1; }
      else if (scrolls && ours) { pre.tabIndex = 0; }
    });
  };
  window.addEventListener("load", markScrollers);
  var resizeTimer;
  window.addEventListener("resize", function () { clearTimeout(resizeTimer); resizeTimer = setTimeout(markScrollers, 200); });
  each($$("details"), function (d) { d.addEventListener("toggle", markScrollers); });

  /* ---------------------------------------------------------------- copy buttons: any <button class="copy" data-copy="…"> */
  var status = document.getElementById("copy-status");
  var toastTimer = null;
  var announce = function (msg) {
    if (!status) return;
    status.textContent = "";
    status.classList.remove("show");
    window.setTimeout(function () {
      status.textContent = msg;
      status.classList.add("show");
      window.clearTimeout(toastTimer);
      toastTimer = window.setTimeout(function () { status.classList.remove("show"); }, 2200);
    }, 30);
  };
  var fallbackCopy = function (text) {
    var ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    var ok = false;
    try { ok = document.execCommand("copy"); } catch (err) { ok = false; }
    document.body.removeChild(ta);
    return ok;
  };
  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".copy");
    if (!btn) return;
    var text = btn.getAttribute("data-copy") || "";
    var done = function (ok) {
      btn.textContent = ok ? "Copied" : "Select";
      btn.classList.toggle("done", ok);
      announce(ok ? "Copied: " + text : "Copy failed. Select the command and copy it by hand.");
      window.clearTimeout(btn._t);
      btn._t = window.setTimeout(function () { btn.textContent = "Copy"; btn.classList.remove("done"); }, 1800);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallbackCopy(text)); });
    } else {
      done(fallbackCopy(text));
    }
  });
})();
