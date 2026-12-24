/* Bubs site: mobile menu, FAQ accordion, copy buttons. The page is complete without this file. */
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");

  /* ---- mobile menu ---- */
  var toggle = document.querySelector(".nav-toggle");
  var menu = document.getElementById("nav-menu");
  if (toggle && menu) {
    var setOpen = function (open) {
      toggle.setAttribute("aria-expanded", open ? "true" : "false");
      toggle.textContent = open ? "Close" : "Menu";
      menu.classList.toggle("open", open);
    };
    toggle.addEventListener("click", function () {
      setOpen(toggle.getAttribute("aria-expanded") !== "true");
    });
    menu.addEventListener("click", function (e) {
      if (e.target.closest("a")) setOpen(false);
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
        setOpen(false);
        toggle.focus();
      }
    });
    window.matchMedia("(min-width: 900px)").addEventListener("change", function (m) {
      if (m.matches) setOpen(false);
    });
  }

  /* ---- FAQ: open in the HTML (readable without JS); collapsed here, first one open ---- */
  var qs = document.querySelectorAll(".q");
  Array.prototype.forEach.call(qs, function (btn, i) {
    var panel = document.getElementById(btn.getAttribute("aria-controls"));
    if (!panel) return;
    var set = function (open) {
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      panel.hidden = !open;
    };
    set(i === 0);
    btn.addEventListener("click", function () {
      set(btn.getAttribute("aria-expanded") !== "true");
    });
  });

  /* ---- copy buttons: any <button class="copy" data-copy="…"> ---- */
  var status = document.getElementById("copy-status");
  var announce = function (msg) {
    if (!status) return;
    status.textContent = "";
    window.setTimeout(function () { status.textContent = msg; }, 30);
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
      btn._t = window.setTimeout(function () {
        btn.textContent = "Copy";
        btn.classList.remove("done");
      }, 1800);
    };
    if (navigator.clipboard && window.isSecureContext) {
      navigator.clipboard.writeText(text).then(function () { done(true); }, function () { done(fallbackCopy(text)); });
    } else {
      done(fallbackCopy(text));
    }
  });
})();
