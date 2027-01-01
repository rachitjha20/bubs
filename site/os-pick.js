/* Suggest the download that fits the visitor's computer.
   The system is read in the page from the browser's own user agent; nothing is stored or sent anywhere.
   Every box starts hidden, so without JavaScript, or when the system can't be told, the page is unchanged
   and every download below stays where it was. For testing, ?os=linux|windows|mac|phone picks one. */
(function () {
  "use strict";

  var REL = "https://github.com/rachitjha20/bubs/releases/download/v2.0.0b54/";

  function detect() {
    var forced = /[?&]os=(linux|windows|mac|phone)\b/.exec(location.search);
    if (forced) return forced[1];
    var ua = navigator.userAgent || "";
    var hint = navigator.userAgentData || null;
    if ((hint && hint.mobile) || /Android|iPhone|iPad|iPod|Mobile/i.test(ua)) return "phone";
    if (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1) return "phone"; /* an iPad asking for the desktop site */
    if (/Windows/.test(ua)) return "windows";
    if (/Macintosh|Mac OS X/.test(ua)) return "mac";
    if (/CrOS/.test(ua)) return null; /* ChromeOS: no route to suggest yet */
    if (/Linux|X11/.test(ua)) return "linux";
    return null;
  }

  function cmd(text, label) {
    return '<div class="cmd" style="margin:12px 0"><pre><code>' + text + '</code></pre>' +
      '<button class="copy" type="button" data-copy="' + text + '" aria-label="' + label + '">Copy</button></div>';
  }

  function others(base, os) {
    var links = [];
    links.push('<a href="' + base + 'desktop/#install">Bubs Desktop for Linux, Windows and Mac</a>');
    links.push('<a href="' + base + 'install/#i-bubs-app">the Bubs app for Windows, Mac and Linux</a>');
    links.push('<a href="' + base + 'install/">every way to install</a>');
    var last = links.pop();
    return '<p class="hint" style="margin:14px 0 0">' + (os === "phone" ? "To read about them now: " : "Not this computer? ") +
      links.join(", ") + (links.length > 1 ? "," : "") + " or " + last + ".</p>";
  }

  function content(os, base) {
    if (os === "linux") {
      return '<h3 class="desk-sub" style="margin-top:0">For your Linux computer: Bubs Desktop</h3>' +
        '<div class="desk-dl" style="margin:12px 0 8px">' +
        '<a class="btn" href="' + REL + 'Bubs_0.28.0_amd64.deb">.deb package <span class="mono">51 MB</span></a> ' +
        '<a class="btn btn-ghost" href="' + REL + 'Bubs_0.28.0_amd64.AppImage">AppImage <span class="mono">129 MB</span></a></div>' +
        '<p class="hint">Bubs Desktop 0.28.0 from the v2.0.0b54 release. Needs WebKitGTK 4.1 and GTK 3: Ubuntu 22.04, Debian 12, Fedora 37 or later.</p>' +
        '<p class="desk-note">The Snap Store still has an older beta, 0.12.1:</p>' +
        cmd("sudo snap install bubs-desktop", "Copy the snap command") +
        others(base, os);
    }
    if (os === "windows") {
      return '<h3 class="desk-sub" style="margin-top:0">For your Windows computer: Bubs Desktop</h3>' +
        '<div class="desk-dl" style="margin:12px 0 8px">' +
        '<a class="btn" href="' + REL + 'Bubs_0.28.0_x64-setup.exe">Windows installer <span class="mono">27 MB</span></a></div>' +
        '<p class="hint">Bubs Desktop 0.28.0 for Windows 10 and 11 (64-bit), from the v2.0.0b54 release. It installs for you only, with no admin rights. ' +
        'It isn\'t signed yet, so SmartScreen warns the first time: choose More info, then Run anyway. ' +
        'Prefer a web dashboard? <a href="' + base + 'install/#i-bubs-app">The Bubs app</a> runs on Windows too.</p>' +
        others(base, os);
    }
    if (os === "mac") {
      return '<h3 class="desk-sub" style="margin-top:0">For your Mac: Bubs Desktop</h3>' +
        '<div class="desk-dl" style="margin:12px 0 8px">' +
        '<a class="btn" href="' + REL + 'Bubs_0.28.0_aarch64.dmg">Mac disk image <span class="mono">34 MB</span></a></div>' +
        '<p class="hint">Bubs Desktop 0.28.0 for Macs with Apple Silicon (M1 or later, macOS 11 or later), from the v2.0.0b54 release. ' +
        'Drag Bubs to Applications and start it from there. It isn\'t signed by an Apple developer account yet: the first time, open System Settings, Privacy &amp; Security and choose Open Anyway next to Bubs. ' +
        'On an Intel Mac, use <a href="' + base + 'install/#i-bubs-app">the Bubs app</a> instead.</p>' +
        others(base, os);
    }
    if (os === "phone") {
      return '<h3 class="desk-sub" style="margin-top:0">Bubs runs on a computer</h3>' +
        '<p class="desk-note">There is no phone or tablet version. Open this page on your Linux, Windows or Mac computer, and it will suggest the right download.</p>' +
        others(base, os);
    }
    return "";
  }

  var os = detect();
  if (!os) return;
  var boxes = document.querySelectorAll("[data-os-pick]");
  for (var i = 0; i < boxes.length; i++) {
    var box = boxes[i];
    box.innerHTML = content(os, box.getAttribute("data-base") || "");
    box.setAttribute("data-os", os);
    box.hidden = false;
  }
})();
