/* Bubs site: small progressive enhancements. The page is complete without this file. */
(function () {
  "use strict";
  var doc = document.documentElement;
  doc.classList.add("js");

  var reduce = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }

  ready(function () {
    /* Sticky nav: solid background once the page scrolls */
    var nav = document.querySelector(".nav");
    function onScroll() { nav.classList.toggle("scrolled", window.scrollY > 8); }
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });

    /* Mobile menu */
    var toggle = document.querySelector(".nav-toggle");
    var menu = document.getElementById("nav-menu");
    function setMenu(open, focusToggle) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      nav.classList.toggle("open", open);
      if (!open && focusToggle) toggle.focus();
    }
    toggle.addEventListener("click", function () {
      setMenu(toggle.getAttribute("aria-expanded") !== "true");
    });
    menu.addEventListener("click", function (e) {
      if (e.target.closest("a")) setMenu(false);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") setMenu(false, true);
    });
    window.addEventListener("resize", function () {
      if (window.innerWidth > 820 && nav.classList.contains("open")) setMenu(false);
    });

    /* FAQ accordion: all answers are open without JS; collapse all but the first */
    var qs = document.querySelectorAll(".q");
    Array.prototype.forEach.call(qs, function (btn, i) {
      var panel = document.getElementById(btn.getAttribute("aria-controls"));
      function set(open) {
        btn.setAttribute("aria-expanded", open ? "true" : "false");
        panel.hidden = !open;
      }
      set(i === 0);
      btn.addEventListener("click", function () {
        set(btn.getAttribute("aria-expanded") !== "true");
      });
    });

    /* Copy buttons */
    var status = document.getElementById("copy-status");
    function fallbackCopy(text) {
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
      return ok ? Promise.resolve() : Promise.reject(new Error("copy failed"));
    }
    Array.prototype.forEach.call(document.querySelectorAll(".copy"), function (btn) {
      var timer;
      btn.addEventListener("click", function () {
        var text = btn.getAttribute("data-copy");
        var p = navigator.clipboard && window.isSecureContext
          ? navigator.clipboard.writeText(text).catch(function () { return fallbackCopy(text); })
          : fallbackCopy(text);
        p.then(function () {
          btn.textContent = "Copied";
          btn.classList.add("copied");
          status.textContent = "";
          setTimeout(function () { status.textContent = "Copied: " + text; }, 30);
        }, function () {
          btn.textContent = "Select";
          status.textContent = "Copy failed. Select the command and copy it by hand.";
        });
        clearTimeout(timer);
        timer = setTimeout(function () {
          btn.textContent = "Copy";
          btn.classList.remove("copied");
        }, 2000);
      });
    });

    /* Scroll reveal (progressive enhancement) */
    var items = document.querySelectorAll(".reveal");
    if (reduce || !("IntersectionObserver" in window)) {
      Array.prototype.forEach.call(items, function (el) { el.classList.add("in"); });
    } else {
      var io = new IntersectionObserver(function (entries) {
        entries.forEach(function (en) {
          if (en.isIntersecting) { en.target.classList.add("in"); io.unobserve(en.target); }
        });
      }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });
      Array.prototype.forEach.call(items, function (el) { io.observe(el); });
    }
  });
})();
