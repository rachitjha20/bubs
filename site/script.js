/* Bubs site: the mobile menu, keyboard access for commands that scroll sideways, and copy buttons.
   Vanilla JS, no dependencies. The page is complete and readable without this file. */
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");

  var each = function (list, fn) { Array.prototype.forEach.call(list, fn); };
  var $$ = function (sel, ctx) { return (ctx || document).querySelectorAll(sel); };

  /* ---------------------------------------------------------------- menu on small screens */
  var toggle = document.querySelector(".menu-btn");
  var menu = document.getElementById("menu");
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
    window.matchMedia("(min-width: 901px)").addEventListener("change", function (m) { if (m.matches) setOpen(false); });
  }

  /* ---------------------------------------------------------------- a link to a section inside a closed round opens it */
  var openTarget = function () {
    var id = decodeURIComponent(location.hash.slice(1));
    var el = id && document.getElementById(id);
    if (el && el.tagName === "DETAILS" && !el.open) { el.open = true; el.scrollIntoView(); }
  };
  window.addEventListener("hashchange", openTarget);
  openTarget();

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
